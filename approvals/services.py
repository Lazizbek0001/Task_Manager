"""Drafts, approval routes, signing and delivery of outgoing/internal documents.

Flow: create_draft → set_route → start_route → decide (approvals, by order
groups) → sign (all signers) → finalize: a number is allocated; outgoing
documents are sent (and delivered as an incoming draft to an organization in
the system); internal documents go to the planned recipients.
"""
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _

from approvals.models import DECIDED_STATUSES, ApprovalRoute, ApprovalStep, PlannedDelivery, Signature
from approvals.signing import get_backend
from approvals.signing.base import SigningError
from documents.models import Correspondent, Document, DocumentEvent, DocumentFile, DocumentRecipient, DocumentType, Hashtag
from documents.notify import notify
from documents.permissions import capability, get_profile, is_branch_admin, is_org_admin
from documents.services.errors import ServiceError
from documents.services.files import add_file
from documents.services.numbering import allocate_number
from organizations.models import Organization
from profiles.models import Profile

EDITABLE_STATUSES = ("draft",)


def _event(document, kind, user, **payload):
    DocumentEvent.objects.create(document=document, kind=kind, actor=get_profile(user), actor_user=user, payload=payload)


def can_sign_documents(profile):
    return bool(profile) and (is_org_admin(profile) or is_branch_admin(profile) or capability(profile).can_sign)


def is_author(user, document):
    profile = get_profile(user)
    return bool(profile) and document.created_by_id == profile.id


# ---------------------------------------------------------------- drafts

def create_draft(user, data, files=(), hashtag_ids=()):
    profile = get_profile(user)
    if not profile or not profile.organization_id:
        raise ServiceError(_("Your user does not have a profile."), status=403)
    direction = data.get("direction") or "outgoing"
    if direction not in ("outgoing", "internal"):
        raise ServiceError(_("Invalid document direction."))
    summary = (data.get("summary") or "").strip()
    if not summary:
        raise ServiceError(_("Summary is required."))
    org = profile.organization
    doc_type_id = str(data.get("doc_type") or "")
    doc_type = DocumentType.objects.filter(
        Q(organization__isnull=True) | Q(organization=org), is_active=True, pk=int(doc_type_id) if doc_type_id.isdigit() else 0,
    ).first()
    if doc_type is None:
        raise ServiceError(_("Choose a document type."))
    if not files:
        raise ServiceError(_("Attach at least one file."))

    correspondent = None
    target = None
    if direction == "outgoing":
        target_id = str(data.get("target_organization") or "")
        if target_id.isdigit():
            target = Organization.objects.filter(pk=int(target_id), is_active=True).exclude(pk=org.pk).first()
            if target is None:
                raise ServiceError(_("Unknown recipient organization."))
        name = (data.get("correspondent_name") or (target.name if target else "")).strip()
        if data.get("correspondent"):
            correspondent = Correspondent.objects.filter(organization=org, pk=data["correspondent"]).first()
        elif name:
            correspondent, _created = Correspondent.objects.get_or_create(organization=org, name=name[:255])
        if correspondent is None:
            raise ServiceError(_("Recipient organization is required for outgoing documents."))

    with transaction.atomic():
        document = Document.objects.create(
            organization=org,
            branch=profile.branch if profile.role != "organization_admin" else None,
            direction=direction,
            doc_type=doc_type,
            status="draft",
            execution_status="none",
            correspondent=correspondent,
            target_organization=target,
            summary=summary[:1000],
            body=(data.get("body") or "").strip(),
            created_by=profile,
            created_by_user=user,
        )
        tags = Hashtag.objects.filter(pk__in=[h for h in hashtag_ids if str(h).isdigit()])
        document.hashtags.set(tags.filter(Q(organization__isnull=True) | Q(organization=org)))
        for index, upload in enumerate(files):
            add_file(document, upload, user, profile, role="main" if index == 0 else "attachment")
        ApprovalRoute.objects.create(document=document, created_by=profile)
    return document


def set_route(user, document, steps, deliveries=()):
    """Replace the route steps (and internal recipients) of a draft.

    steps: [{"profile": id, "order": int, "kind": "approve"|"sign", "is_strict": bool}]
    deliveries: [{"profile": id, "purpose": "info"|"execution"}] (internal documents)
    """
    if not is_author(user, document):
        raise ServiceError(_("Only the author can change the route."), status=403)
    if document.status not in EDITABLE_STATUSES:
        raise ServiceError(_("The route can be changed only while the document is a draft."))

    ids = {int(s["profile"]) for s in steps if str(s.get("profile", "")).isdigit()}
    profiles = {p.pk: p for p in Profile.objects.filter(pk__in=ids, organization_id=document.organization_id)}
    if len(profiles) != len(ids):
        raise ServiceError(_("Some employees are not in this organization."))

    clean = []
    for raw in steps:
        profile = profiles.get(int(raw["profile"])) if str(raw.get("profile", "")).isdigit() else None
        if profile is None:
            continue
        kind = "sign" if raw.get("kind") == "sign" else "approve"
        if kind == "sign" and not can_sign_documents(profile):
            raise ServiceError(_("%(name)s cannot sign documents.") % {"name": profile.full_name})
        order = int(raw.get("order") or 1)
        clean.append(ApprovalStep(profile=profile, kind=kind, order=max(1, min(order, 50)),
                                  is_strict=bool(raw.get("is_strict"))))
    if not any(s.kind == "sign" for s in clean):
        raise ServiceError(_("Add at least one signer."))

    route = document.approval_route
    with transaction.atomic():
        route.steps.all().delete()
        for step in clean:
            step.route = route
        ApprovalStep.objects.bulk_create(clean)

        if document.direction == "internal":
            PlannedDelivery.objects.filter(document=document).delete()
            wanted = {(int(d["profile"]), d.get("purpose") if d.get("purpose") in ("info", "execution") else "info")
                      for d in deliveries if str(d.get("profile", "")).isdigit()}
            valid = set(Profile.objects.filter(pk__in=[p for p, _ in wanted], organization_id=document.organization_id)
                        .values_list("pk", flat=True))
            PlannedDelivery.objects.bulk_create(
                [PlannedDelivery(document=document, profile_id=p, purpose=purpose) for p, purpose in wanted if p in valid]
            )
    return route


# ---------------------------------------------------------------- route flow

def _activate_next(route):
    """Activate the next group of waiting steps; returns True if something was activated."""
    waiting = route.steps.filter(status="waiting")
    approvals_left = waiting.filter(kind="approve")
    if approvals_left.exists():
        group = approvals_left.order_by("order").first().order
        batch = approvals_left.filter(order=group)
        stage = "on_approval"
    else:
        batch = waiting.filter(kind="sign")
        stage = "on_signing"
    profiles = list(batch.select_related("profile").values_list("profile_id", flat=True))
    if not profiles:
        return False
    batch.update(status="pending", activated_at=timezone.now())
    document = route.document
    if document.status != stage:
        Document.objects.filter(pk=document.pk).update(status=stage)
        document.status = stage
    for profile in Profile.objects.filter(pk__in=profiles):
        title = _("Document to sign") if stage == "on_signing" else _("Document for approval")
        notify(profile, title, document.summary[:200], document)
    return True


def start_route(user, document):
    if not is_author(user, document):
        raise ServiceError(_("Only the author can send the document for approval."), status=403)
    if document.status not in EDITABLE_STATUSES:
        raise ServiceError(_("This document is already on approval."))
    route = document.approval_route
    if not route.steps.filter(kind="sign").exists():
        raise ServiceError(_("Add at least one signer."))
    if not document.files.filter(role="main").exists():
        raise ServiceError(_("Attach at least one file."))

    with transaction.atomic():
        route.steps.update(status="waiting", comment="", decided_at=None, activated_at=None)
        route.status = "in_progress"
        route.round += 1
        route.started_at = timezone.now()
        route.finished_at = None
        route.save()
        document.files.update(is_locked=True)
        _event(document, "route_started", user, round=route.round)
        _activate_next(route)
    return route


def cancel_route(user, document):
    if not is_author(user, document):
        raise ServiceError(_("Only the author can cancel the approval."), status=403)
    if document.status not in ("on_approval", "on_signing"):
        raise ServiceError(_("This document is not on approval."))
    route = document.approval_route
    with transaction.atomic():
        route.steps.filter(status__in=["waiting", "pending"]).update(status="cancelled")
        route.status = "cancelled"
        route.finished_at = timezone.now()
        route.save()
        _back_to_draft(document)
        _event(document, "route_cancelled", user)
    return route


def _back_to_draft(document):
    Document.objects.filter(pk=document.pk).update(status="draft")
    document.status = "draft"
    document.files.update(is_locked=False)


def _my_pending_step(user, document, kind):
    profile = get_profile(user)
    step = (
        ApprovalStep.objects.select_related("route", "route__document")
        .filter(route__document=document, profile=profile, kind=kind, status="pending")
        .first()
    ) if profile else None
    if step is None:
        raise ServiceError(_("You have no pending decision on this document."), status=403)
    return step


def _summarize(route):
    statuses = list(route.steps.values_list("status", "is_strict"))
    if any(s == "approved_with_remarks" or (s == "rejected" and not strict) for s, strict in statuses):
        return "partially_approved"
    return "approved"


def decide(user, document, decision, comment=""):
    """An approver approves, approves with remarks or rejects."""
    if decision not in ("approved", "approved_with_remarks", "rejected"):
        raise ServiceError(_("Invalid decision."))
    comment = (comment or "").strip()
    if decision in ("approved_with_remarks", "rejected") and not comment:
        raise ServiceError(_("Please write a comment."))
    step = _my_pending_step(user, document, "approve")
    route = step.route

    with transaction.atomic():
        step.status = decision
        step.comment = comment[:4000]
        step.decided_at = timezone.now()
        step.save()
        _event(document, decision, user, comment=comment[:500])
        if document.created_by_id:
            notify(document.created_by, _("Approval decision: %(decision)s") % {"decision": step.get_status_display()},
                   comment[:200], document)

        if decision == "rejected" and step.is_strict:
            route.steps.filter(status__in=["waiting", "pending"]).update(status="cancelled")
            route.status = "rejected"
            route.finished_at = timezone.now()
            route.save()
            _back_to_draft(document)
            return route

        if not route.steps.filter(kind="approve", status="pending").exists():
            _activate_next(route)
    return route


def sign(request, document, payload):
    """A signer signs the locked main file with the configured backend."""
    user = request.user
    step = _my_pending_step(user, document, "sign")
    main = document.files.filter(role="main").order_by("-version").first()
    if main is None:
        raise ServiceError(_("Attach at least one file."))
    backend = get_backend()
    try:
        data, certificate = backend.sign(request, step, main.sha256, payload)
    except SigningError as error:
        raise ServiceError(error.message, error.status)

    route = step.route
    with transaction.atomic():
        Signature.objects.create(
            step=step, document=document, file=main, signer=step.profile, signer_user=user,
            backend=backend.name, content_sha256=main.sha256, signature_data=data,
            certificate_info=certificate, is_legal=backend.is_legal,
        )
        step.status = "signed"
        step.decided_at = timezone.now()
        step.save()
        _event(document, "signed", user, backend=backend.name)
        if not route.steps.filter(kind="sign").exclude(status="signed").exists():
            route.status = _summarize(route)
            route.finished_at = timezone.now()
            route.save()
            _finalize(user, document)
    return step


def refuse_signing(user, document, comment):
    comment = (comment or "").strip()
    if not comment:
        raise ServiceError(_("Please write a comment."))
    step = _my_pending_step(user, document, "sign")
    route = step.route
    with transaction.atomic():
        step.status = "rejected"
        step.comment = comment[:4000]
        step.decided_at = timezone.now()
        step.save()
        route.steps.filter(status__in=["waiting", "pending"]).update(status="cancelled")
        route.status = "rejected"
        route.finished_at = timezone.now()
        route.save()
        _back_to_draft(document)
        _event(document, "rejected", user, comment=comment[:500], step_kind="sign")
        if document.created_by_id:
            notify(document.created_by, _("Signing refused"), comment[:200], document)
    return route


# ---------------------------------------------------------------- delivery

def _finalize(user, document):
    today = timezone.localdate()
    journal, number, code = allocate_number(document.organization, document.direction, today)
    document.journal, document.reg_number, document.reg_code, document.reg_date = journal, number, code, today
    document.status = "sent" if document.direction == "outgoing" else "registered"
    document.registered_by = document.created_by
    document.save()

    if document.direction == "internal":
        for planned in PlannedDelivery.objects.filter(document=document).select_related("profile"):
            DocumentRecipient.objects.get_or_create(
                document=document, profile=planned.profile, purpose=planned.purpose,
                defaults={"sent_by": document.created_by},
            )
            notify(planned.profile, _("New document %(code)s") % {"code": code}, document.summary[:200], document)
    elif document.target_organization_id:
        _deliver_to_organization(document)
    if document.created_by_id:
        notify(document.created_by, _("Document %(code)s is signed") % {"code": code}, document.summary[:200], document)


def _deliver_to_organization(document):
    """Create an incoming draft in the recipient organization ("awaiting arrival")."""
    target = document.target_organization
    sender, _created = Correspondent.objects.get_or_create(organization=target, name=document.organization.name[:255])
    copy = Document.objects.create(
        organization=target,
        direction="incoming",
        doc_type=document.doc_type,
        status="draft",
        execution_status="none",
        outgoing_number=document.reg_code,
        outgoing_date=document.reg_date,
        correspondent=sender,
        signed_by_text=", ".join(
            s.signer.full_name for s in document.signatures.select_related("signer")
        )[:255],
        summary=document.summary,
        body=document.body,
        delivery_method="edo",
        source_document=document,
    )
    for original in document.files.all():
        with original.file.open("rb") as handle:
            content = ContentFile(handle.read(), name=original.original_name)
        clone = DocumentFile(
            document=copy, original_name=original.original_name, size=original.size, sha256=original.sha256,
            content_type=original.content_type, role=original.role, version=original.version,
            uploaded_at=timezone.now(),
        )
        clone.file.save(original.original_name, content, save=False)
        clone.save()
    DocumentEvent.objects.create(document=document, kind="delivered", payload={"organization": target.name, "copy": copy.pk})
    DocumentEvent.objects.create(document=copy, kind="delivered", payload={"from": document.organization.name})
    return copy


def accept_arrival(user, document):
    """A registrar of the recipient organization registers a delivered incoming draft."""
    from documents.permissions import can_register

    profile = get_profile(user)
    if not can_register(user) or profile.organization_id != document.organization_id:
        raise ServiceError(_("You are not allowed to register documents."), status=403)
    if document.direction != "incoming" or document.status != "draft" or not document.source_document_id:
        raise ServiceError(_("This document is not awaiting registration."))
    today = timezone.localdate()
    with transaction.atomic():
        journal, number, code = allocate_number(document.organization, "incoming", today)
        document.journal, document.reg_number, document.reg_code, document.reg_date = journal, number, code, today
        document.status = "registered"
        document.execution_status = "awaiting_resolution"
        document.registered_by = profile
        document.branch = profile.branch if profile.role != "organization_admin" else None
        document.save()
        _event(document, "registered", user, reg_code=code)
    return document


def decided_or_active(step):
    return step.status in DECIDED_STATUSES or step.status == "pending"
