"""Querysets for the document lists: boxes, search filters and tab counters.

Every tab count is computed with the same Q as the tab filter, so the number
on a tab always equals the length of the list it opens.
"""
from django.db.models import Count, Q
from django.utils import timezone

from documents.models import Document, DocumentRecipient
from documents.permissions import get_profile, registry_scope
from documents.search import normalize

BOXES = ("incoming", "my", "registry", "control", "approvals", "signing", "outgoing", "awaiting", "appeals")

# Boxes whose rows are not Document objects, and the path from the row to its document.
ROW_DOCUMENT_PREFIX = {"incoming": "document__", "approvals": "route__document__", "signing": "route__document__"}

OPEN_EXECUTION = ("awaiting_resolution", "in_progress", "rework", "on_review")


def _execution_tabs(prefix=""):
    """Tabs about execution, as (key, Q) on Document fields (prefixed for inbox rows)."""
    today = timezone.localdate()

    def q(**kwargs):
        return Q(**{prefix + k: v for k, v in kwargs.items()})

    return [
        ("in_progress", q(execution_status__in=["in_progress", "rework"])),
        ("overdue", q(execution_status__in=OPEN_EXECUTION, control_due_date__lt=today)),
        ("on_review", q(execution_status="on_review")),
        ("completed", q(execution_status__in=["completed", "completed_late"])),
        ("completed_late", q(execution_status="completed_late")),
        ("rework", q(execution_status="rework")),
    ]


def tabs_for(box):
    """Ordered (key, Q) pairs for the tabs of a box."""
    if box == "incoming":
        return (
            [("all", Q()), ("unseen", Q(first_seen_at__isnull=True))]
            + _execution_tabs("document__")
            + [
                ("execution", Q(purpose="execution")),
                ("co_execution", Q(purpose="co_execution")),
                ("info", Q(purpose="info")),
                ("acknowledged", Q(acknowledged_at__isnull=False)),
                ("cancelled", Q(document__status="cancelled")),
            ]
        )
    if box == "control":
        return [("all", Q())] + _execution_tabs()
    if box == "approvals":
        return [
            ("pending", Q(status="pending")),
            ("approved", Q(status="approved")),
            ("approved_with_remarks", Q(status="approved_with_remarks")),
            ("rejected", Q(status="rejected")),
            ("strict", Q(is_strict=True, status="approved")),
            ("cancelled", Q(status="cancelled")),
            ("all", Q()),
        ]
    if box == "signing":
        return [
            ("pending", Q(status="pending")),
            ("signed", Q(status="signed")),
            ("rejected", Q(status="rejected")),
            ("all", Q()),
        ]
    if box == "outgoing":
        return [
            ("all", Q()),
            ("draft", Q(status="draft")),
            ("on_approval", Q(status="on_approval")),
            ("on_signing", Q(status="on_signing")),
            ("sent", Q(status__in=["sent", "registered"])),
            ("cancelled", Q(status="cancelled")),
        ]
    if box == "awaiting":
        return [("all", Q())]
    if box == "appeals":
        today = timezone.localdate()
        open_q = Q(execution_status__in=OPEN_EXECUTION)
        return (
            [("all", Q()), ("awaiting_resolution", Q(execution_status="awaiting_resolution"))]
            + [(f"due_{n}", open_q & Q(control_due_date=today + timezone.timedelta(days=n))) for n in (1, 2, 3)]
            + _execution_tabs()
        )
    return (
        [
            ("all", Q()),
            ("incoming", Q(direction="incoming")),
            ("outgoing", Q(direction="outgoing")),
            ("internal", Q(direction="internal")),
            ("awaiting_resolution", Q(execution_status="awaiting_resolution")),
        ]
        + _execution_tabs()
        + [("cancelled", Q(status="cancelled"))]
    )


def box_queryset(user, box):
    """Rows of a box: DocumentRecipient for "incoming", Document otherwise."""
    profile = get_profile(user)
    if box == "incoming":
        if not profile:
            return DocumentRecipient.objects.none()
        return (
            DocumentRecipient.objects.filter(profile=profile)
            .exclude(document__status="draft")
            .select_related("document", "document__doc_type", "document__correspondent", "sent_by")
            .order_by("-sent_at", "-id")
        )
    if box == "my":
        if not profile:
            return Document.objects.none()
        docs = Document.objects.filter(Q(created_by=profile) | Q(registered_by=profile)).distinct()
    elif box == "registry":
        docs = registry_scope(user)
    elif box == "control":
        if not profile:
            return Document.objects.none()
        docs = Document.objects.filter(
            Q(resolutions__controller=profile) | Q(resolutions__author=profile),
            resolutions__is_controlled=True,
        ).exclude(status="cancelled").distinct()
    elif box in ("approvals", "signing"):
        from approvals.models import ApprovalStep

        if not profile:
            return ApprovalStep.objects.none()
        return (
            ApprovalStep.objects.filter(profile=profile, kind="approve" if box == "approvals" else "sign")
            .exclude(status="waiting")
            .select_related("route", "route__document", "route__document__doc_type", "route__document__correspondent")
            .order_by("-activated_at", "-id")
        )
    elif box == "outgoing":
        if not profile:
            return Document.objects.none()
        docs = Document.objects.filter(direction__in=["outgoing", "internal"]).filter(
            Q(created_by=profile)
            | (Q(pk__in=registry_scope(user).values("pk")) & ~Q(status="draft"))
        ).distinct()
        return docs.select_related("doc_type", "correspondent", "branch").order_by("-created", "-id")
    elif box == "appeals":
        from documents.permissions import document_scope

        docs = document_scope(user).filter(direction="appeal").select_related("appeal")
        return docs.select_related("doc_type", "branch").order_by("control_due_date", "-reg_date", "-id")
    elif box == "awaiting":
        from documents.permissions import can_register

        if not profile or not can_register(user):
            return Document.objects.none()
        docs = Document.objects.filter(
            organization_id=profile.organization_id, direction="incoming", status="draft",
            source_document__isnull=False,
        )
        return docs.select_related("doc_type", "correspondent").order_by("-created", "-id")
    else:
        return Document.objects.none()
    return docs.select_related("doc_type", "correspondent", "branch").order_by("-reg_date", "-id")


def apply_search(rows, box, params):
    """Search panel filters. Field names are relative to Document."""
    prefix = ROW_DOCUMENT_PREFIX.get(box, "")

    def f(name):
        return prefix + name

    q = normalize(params.get("q", ""))
    if q:
        for word in q.split():
            rows = rows.filter(**{f("search_text__contains"): word})
    reg = (params.get("reg") or "").strip()
    if reg:
        rows = rows.filter(**{f("reg_code__icontains"): reg})
    out = (params.get("out") or "").strip()
    if out:
        rows = rows.filter(**{f("outgoing_number__icontains"): out})
    for param, field in (("doc_type", "doc_type_id"), ("correspondent", "correspondent_id"), ("hashtag", "hashtags")):
        value = params.get(param)
        if value and str(value).isdigit():
            rows = rows.filter(**{f(field): int(value)})
    if params.get("date_from"):
        rows = rows.filter(**{f("reg_date__gte"): params["date_from"]})
    if params.get("date_to"):
        rows = rows.filter(**{f("reg_date__lte"): params["date_to"]})
    if params.get("hashtag"):
        rows = rows.distinct()
    return rows


def tab_counts(rows, box):
    return rows.order_by().aggregate(**{
        key: Count("id", filter=q, distinct=True) for key, q in tabs_for(box)
    })


def apply_tab(rows, box, tab):
    for key, q in tabs_for(box):
        if key == tab:
            return rows.filter(q)
    return rows
