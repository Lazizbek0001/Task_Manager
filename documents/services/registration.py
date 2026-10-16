"""Registering documents in the organization's journal."""
from datetime import datetime
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _

from documents.models import Correspondent, Document, DocumentEvent, DocumentType, Hashtag
from documents.permissions import can_register, get_profile
from documents.services.errors import ServiceError
from documents.services.files import add_file
from documents.services.numbering import allocate_number

REGISTERABLE_DIRECTIONS = ("incoming", "internal")


def _parse_date(value):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        raise ServiceError(_("Invalid date."))


def register_document(user, data, files=(), hashtag_ids=()):
    """Register an incoming (or internal) document with its files.

    data keys: direction, doc_type, summary, body, outgoing_number, outgoing_date,
    correspondent (id) or correspondent_name (new), signed_by_text, pages,
    delivery_method, control_due_date.
    """
    profile = get_profile(user)
    if not can_register(user):
        raise ServiceError(_("You are not allowed to register documents."), status=403)

    organization = profile.organization
    direction = data.get("direction") or "incoming"
    if direction not in REGISTERABLE_DIRECTIONS:
        raise ServiceError(_("Invalid document direction."))

    summary = (data.get("summary") or "").strip()
    if not summary:
        raise ServiceError(_("Summary is required."))

    doc_type_id = str(data.get("doc_type") or "")
    doc_type = None
    if doc_type_id.isdigit():
        doc_type = (
            DocumentType.objects.filter(is_active=True, pk=int(doc_type_id))
            .filter(Q(organization__isnull=True) | Q(organization=organization))
            .first()
        )
    if doc_type is None:
        raise ServiceError(_("Choose a document type."))

    correspondent = None
    if data.get("correspondent"):
        correspondent = Correspondent.objects.filter(organization=organization, pk=data["correspondent"]).first()
        if correspondent is None:
            raise ServiceError(_("Unknown sender organization."))
    elif (data.get("correspondent_name") or "").strip():
        correspondent, _created = Correspondent.objects.get_or_create(
            organization=organization, name=data["correspondent_name"].strip()[:255],
        )
    if direction == "incoming" and correspondent is None:
        raise ServiceError(_("Sender organization is required for incoming documents."))

    if not files:
        raise ServiceError(_("Attach at least one file."))

    today = timezone.localdate()
    with transaction.atomic():
        journal, number, code = allocate_number(organization, direction, today)
        document = Document(
            organization=organization,
            branch=profile.branch if profile.role != "organization_admin" else None,
            direction=direction,
            doc_type=doc_type,
            status="registered",
            execution_status="awaiting_resolution" if direction == "incoming" else "none",
            journal=journal,
            reg_number=number,
            reg_code=code,
            reg_date=today,
            outgoing_number=(data.get("outgoing_number") or "").strip()[:60],
            outgoing_date=_parse_date(data.get("outgoing_date")),
            correspondent=correspondent,
            signed_by_text=(data.get("signed_by_text") or "").strip()[:255],
            summary=summary[:1000],
            body=(data.get("body") or "").strip(),
            pages=int(data["pages"]) if str(data.get("pages") or "").isdigit() else None,
            delivery_method=data.get("delivery_method") or "edo",
            control_due_date=_parse_date(data.get("control_due_date")),
            is_controlled=bool(data.get("control_due_date")),
            created_by=profile,
            created_by_user=user,
            registered_by=profile,
        )
        document.save()

        tags = Hashtag.objects.filter(pk__in=[h for h in hashtag_ids if str(h).isdigit()])
        tags = tags.filter(Q(organization__isnull=True) | Q(organization=organization))
        document.hashtags.set(tags)

        for index, upload in enumerate(files):
            add_file(document, upload, user, profile, role="main" if index == 0 else "attachment")

        DocumentEvent.objects.create(
            document=document, kind="registered", actor=profile, actor_user=user,
            payload={"reg_code": code},
        )
    return document


@transaction.atomic
def cancel_document(user, document, reason=""):
    from documents.permissions import can_manage

    if not can_manage(user, document):
        raise ServiceError(_("You cannot cancel this document."), status=403)
    document.status = "cancelled"
    document.save(update_fields=["status", "updated"])
    DocumentEvent.objects.create(
        document=document, kind="cancelled", actor=get_profile(user), actor_user=user,
        payload={"reason": (reason or "")[:500]},
    )
    return document
