"""Citizen appeals: registered in their own journal with a legal answer deadline."""
import re
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from documents.models import AppealDetails, Document, DocumentEvent, DocumentType
from documents.permissions import can_register, get_profile
from documents.services.errors import ServiceError
from documents.services.files import add_file
from documents.services.numbering import allocate_number

_DIGITS = re.compile(r"\D+")


def legal_due_date(on_date):
    return on_date + timedelta(days=settings.EDO_APPEAL_DUE_DAYS)


def register_appeal(user, data, files=()):
    if not can_register(user):
        raise ServiceError(_("You are not allowed to register documents."), status=403)
    profile = get_profile(user)

    name = (data.get("applicant_full_name") or "").strip()
    if not name:
        raise ServiceError(_("Applicant name is required."))
    summary = (data.get("summary") or "").strip()
    if not summary:
        raise ServiceError(_("Summary is required."))
    pin = _DIGITS.sub("", data.get("applicant_pin") or "")
    if pin and len(pin) != 14:
        raise ServiceError(_("PINFL must contain 14 digits."))
    email = (data.get("email") or "").strip()
    if email:
        try:
            validate_email(email)
        except ValidationError:
            raise ServiceError(_("Invalid e-mail."))
    appeal_type = data.get("appeal_type") or "application"
    if appeal_type not in dict(AppealDetails.TYPE_CHOICES):
        raise ServiceError(_("Invalid appeal type."))
    channel = data.get("channel") or "written"
    if channel not in dict(AppealDetails.CHANNEL_CHOICES):
        raise ServiceError(_("Invalid channel."))

    doc_type = DocumentType.objects.filter(organization__isnull=True, code="appeal").first() or \
        DocumentType.objects.filter(is_active=True).first()
    today = timezone.localdate()
    due = legal_due_date(today)

    with transaction.atomic():
        journal, number, code = allocate_number(profile.organization, "appeal", today)
        document = Document.objects.create(
            organization=profile.organization,
            branch=profile.branch if profile.role != "organization_admin" else None,
            direction="appeal",
            doc_type=doc_type,
            status="registered",
            execution_status="awaiting_resolution",
            journal=journal, reg_number=number, reg_code=code, reg_date=today,
            summary=summary[:1000],
            body=(data.get("body") or "").strip(),
            signed_by_text=name[:255],
            delivery_method="edo" if channel == "portal" else "hand",
            control_due_date=due,
            is_controlled=True,
            created_by=profile, created_by_user=user, registered_by=profile,
        )
        AppealDetails.objects.create(
            document=document,
            applicant_full_name=name[:255],
            applicant_pin=pin,
            phone=(data.get("phone") or "").strip()[:30],
            email=email,
            address=(data.get("address") or "").strip()[:500],
            appeal_type=appeal_type,
            channel=channel,
            legal_due_date=due,
        )
        for index, upload in enumerate(files):
            add_file(document, upload, user, profile, role="main" if index == 0 else "attachment")
        DocumentEvent.objects.create(document=document, kind="registered", actor=profile, actor_user=user,
                                     payload={"reg_code": code})
    return document


def log_personal_data_view(user, document):
    """Each opening of an appeal card with personal data is recorded once per day per user."""
    profile = get_profile(user)
    today = timezone.localdate()
    exists = DocumentEvent.objects.filter(
        document=document, kind="personal_data_viewed", actor_user=user, created__date=today,
    ).exists()
    if not exists:
        DocumentEvent.objects.create(document=document, kind="personal_data_viewed", actor=profile, actor_user=user)
