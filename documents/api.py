"""JSON endpoints for the document pages."""
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from documents import selectors
from documents.models import Correspondent, DocumentType, Hashtag
from documents.permissions import can_manage, can_register, document_scope, get_profile
from documents.services.distribution import acknowledge, send_document
from documents.services.errors import ServiceError
from documents.services.files import add_file
from documents.services.registration import cancel_document, register_document
from organizations.models import Organization
from profiles.models import Profile


def json_endpoint(view):
    """login_required for JSON + ServiceError -> {"success": false, "message": ...}."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({"success": False, "message": _("Please log in.")}, status=401)
        try:
            return view(request, *args, **kwargs)
        except ServiceError as error:
            return JsonResponse({"success": False, "message": error.message}, status=error.status)
    return wrapper


def _date(value):
    return value.strftime("%d.%m.%Y") if value else ""


def serialize_document(doc):
    return {
        "id": doc.pk,
        "url": reverse("edo_document_detail", args=[doc.pk]),
        "reg_code": doc.reg_code,
        "reg_date": _date(doc.reg_date),
        "direction": doc.direction,
        "direction_display": doc.get_direction_display(),
        "doc_type": doc.doc_type.name if doc.doc_type_id else "",
        "correspondent": doc.correspondent.name if doc.correspondent_id else "",
        "outgoing_number": doc.outgoing_number,
        "outgoing_date": _date(doc.outgoing_date),
        "summary": doc.summary,
        "status": doc.status,
        "status_display": doc.get_status_display(),
        "execution_status": doc.execution_status,
        "execution_display": doc.get_execution_status_display(),
        "control_due_date": _date(doc.control_due_date),
    }


@require_GET
@json_endpoint
def document_list(request):
    box = request.GET.get("box", "incoming")
    if box not in selectors.BOXES:
        raise ServiceError(_("Unknown list."), status=404)

    rows = selectors.apply_search(selectors.box_queryset(request.user, box), box, request.GET)
    counts = selectors.tab_counts(rows, box)
    rows = selectors.apply_tab(rows, box, request.GET.get("tab", "all"))

    per_page = request.GET.get("per_page", "20")
    per_page = int(per_page) if per_page in ("10", "20", "50") else 20
    page = Paginator(rows, per_page).get_page(request.GET.get("page", 1))

    items = []
    for row in page.object_list:
        if box in ("approvals", "signing"):
            item = serialize_document(row.route.document)
            item.update({
                "step_status": row.status,
                "step_status_display": row.get_status_display(),
                "is_strict": row.is_strict,
                "order": row.order,
                "activated_at": row.activated_at.strftime("%d.%m.%Y %H:%M") if row.activated_at else "",
                "decided_at": row.decided_at.strftime("%d.%m.%Y %H:%M") if row.decided_at else "",
                "unseen": row.status == "pending",
            })
        elif box == "incoming":
            item = serialize_document(row.document)
            item.update({
                "purpose": row.purpose,
                "purpose_display": row.get_purpose_display(),
                "unseen": row.first_seen_at is None,
                "acknowledged": row.acknowledged_at is not None,
                "sent_at": row.sent_at.strftime("%d.%m.%Y %H:%M"),
                "sent_by": row.sent_by.full_name if row.sent_by_id else "",
            })
        else:
            item = serialize_document(row)
            if box == "appeals" and hasattr(row, "appeal"):
                item.update({
                    "applicant": row.appeal.applicant_full_name,
                    "applicant_pin": row.appeal.masked_pin,
                    "appeal_type_display": row.appeal.get_appeal_type_display(),
                    "channel_display": row.appeal.get_channel_display(),
                    "legal_due_date": _date(row.appeal.legal_due_date),
                })
        items.append(item)

    return JsonResponse({
        "success": True,
        "items": items,
        "tab_counts": counts,
        "pagination": {
            "page": page.number,
            "total_pages": page.paginator.num_pages,
            "total_items": page.paginator.count,
            "start": page.start_index() if page.paginator.count else 0,
            "end": page.end_index() if page.paginator.count else 0,
            "has_prev": page.has_previous(),
            "has_next": page.has_next(),
        },
    })


@require_POST
@json_endpoint
def document_create(request):
    from django.db import transaction

    with transaction.atomic():
        document = register_document(
            request.user,
            request.POST,
            files=request.FILES.getlist("files"),
            hashtag_ids=request.POST.getlist("hashtags"),
        )
        recipients = request.POST.getlist("recipients")
        if recipients:
            send_document(request.user, document, recipients, purpose=request.POST.get("purpose", "info"))
    return JsonResponse({
        "success": True,
        "message": _("Document %(code)s registered.") % {"code": document.reg_code},
        "url": reverse("edo_document_detail", args=[document.pk]),
    })


def _managed_document(request, pk):
    document = get_object_or_404(document_scope(request.user), pk=pk)
    if not can_manage(request.user, document):
        raise ServiceError(_("You cannot change this document."), status=403)
    return document


@require_POST
@json_endpoint
def document_add_files(request, pk):
    from django.db import transaction

    document = _managed_document(request, pk)
    if document.status in ("on_approval", "on_signing", "sent") or document.files.filter(is_locked=True).exists():
        raise ServiceError(_("Files cannot be changed while the document is on approval or after signing."))
    uploads = request.FILES.getlist("files")
    if not uploads:
        raise ServiceError(_("Choose a file."))
    with transaction.atomic():
        stored = [add_file(document, f, request.user, get_profile(request.user)) for f in uploads]
    return JsonResponse({"success": True, "message": _("Files added."), "count": len(stored)})


@require_POST
@json_endpoint
def document_send(request, pk):
    document = get_object_or_404(document_scope(request.user), pk=pk)
    sent = send_document(request.user, document, request.POST.getlist("profiles"), request.POST.get("purpose", "info"))
    return JsonResponse({"success": True, "message": _("Sent to %(count)s employees.") % {"count": sent}, "count": sent})


@require_POST
@json_endpoint
def document_acknowledge(request, pk):
    document = get_object_or_404(document_scope(request.user), pk=pk)
    acknowledge(request.user, document)
    return JsonResponse({"success": True, "message": _("Marked as acknowledged.")})


@require_POST
@json_endpoint
def document_cancel(request, pk):
    document = get_object_or_404(document_scope(request.user), pk=pk)
    cancel_document(request.user, document, request.POST.get("reason", ""))
    return JsonResponse({"success": True, "message": _("Document cancelled.")})


@require_GET
@json_endpoint
def lookups(request):
    from approvals.services import can_sign_documents

    profile = get_profile(request.user)
    org_id = profile.organization_id if profile else None
    org_q = Q(organization__isnull=True) | Q(organization_id=org_id)
    employees = Profile.objects.filter(organization_id=org_id).select_related("branch", "user", "edo") if org_id else []
    return JsonResponse({
        "success": True,
        "can_register": can_register(request.user),
        "doc_types": [{"id": t.pk, "name": t.name} for t in DocumentType.objects.filter(org_q, is_active=True)],
        "correspondents": [
            {"id": c.pk, "name": c.name}
            for c in Correspondent.objects.filter(organization_id=org_id, is_active=True)
        ] if org_id else [],
        "hashtags": [{"id": h.pk, "name": h.name, "color": h.color} for h in Hashtag.objects.filter(org_q)],
        "employees": [
            {"id": p.pk, "name": p.full_name, "branch": p.branch.name if p.branch_id else "",
             "can_sign": can_sign_documents(p)}
            for p in employees
        ],
        "organizations": [
            {"id": o.pk, "name": o.name}
            for o in Organization.objects.filter(is_active=True).exclude(pk=org_id).order_by("name")
        ],
    })


# ---- Resolutions (phase 2) ----

def _resolution(request, pk):
    from documents.models import Resolution

    return get_object_or_404(
        Resolution.objects.select_related("document", "task").filter(document__in=document_scope(request.user)),
        pk=pk,
    )


@require_POST
@json_endpoint
def resolution_create(request, pk):
    from documents.models import Resolution
    from documents.services.resolutions import create_resolution

    document = get_object_or_404(document_scope(request.user), pk=pk)
    parent = None
    if request.POST.get("parent"):
        parent = get_object_or_404(Resolution, pk=request.POST["parent"], document=document)
    resolution = create_resolution(
        request.user, document,
        text=request.POST.get("text", ""),
        responsible_id=request.POST.get("responsible"),
        co_executor_ids=request.POST.getlist("co_executors"),
        due_date=request.POST.get("due_date") or None,
        controller_id=request.POST.get("controller") or None,
        info_ids=request.POST.getlist("info"),
        parent=parent,
    )
    return JsonResponse({"success": True, "message": _("Resolution created."), "id": resolution.pk})


def _resolution_action(service, message):
    @require_POST
    @json_endpoint
    def view(request, pk):
        resolution = _resolution(request, pk)
        service(request, resolution)
        return JsonResponse({"success": True, "message": str(message)})
    return view


def _accept(request, resolution):
    from documents.services.resolutions import accept_execution
    accept_execution(request.user, resolution)


def _return(request, resolution):
    from documents.services.resolutions import return_for_rework
    comment = request.POST.get("comment", "").strip()
    if not comment:
        raise ServiceError(_("Reject comment is required."))
    return_for_rework(request.user, resolution, comment)


def _retake(request, resolution):
    from documents.services.resolutions import retake_under_control
    retake_under_control(request.user, resolution, request.POST.get("due_date"), request.POST.get("comment", ""))


def _uncontrol(request, resolution):
    from documents.services.resolutions import remove_from_control
    remove_from_control(request.user, resolution)


def _cancel(request, resolution):
    from documents.services.resolutions import cancel_resolution
    cancel_resolution(request.user, resolution)


from django.utils.translation import gettext_lazy as _lazy  # noqa: E402

resolution_accept = _resolution_action(_accept, _lazy("Execution accepted."))
resolution_return = _resolution_action(_return, _lazy("Sent back for rework."))
resolution_retake = _resolution_action(_retake, _lazy("Re-taken under control."))
resolution_uncontrol = _resolution_action(_uncontrol, _lazy("Removed from control."))
resolution_cancel = _resolution_action(_cancel, _lazy("Resolution cancelled."))


@require_POST
@json_endpoint
def appeal_create(request):
    from documents.services.appeals import register_appeal

    document = register_appeal(request.user, request.POST, files=request.FILES.getlist("files"))
    return JsonResponse({
        "success": True,
        "message": _("Appeal %(code)s registered.") % {"code": document.reg_code},
        "url": reverse("edo_document_detail", args=[document.pk]),
    })
