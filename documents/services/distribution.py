"""Sending documents to people and tracking whether they saw them."""
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from documents.models import DocumentEvent, DocumentRecipient
from documents.notify import notify
from documents.permissions import can_manage, get_profile
from documents.services.errors import ServiceError
from profiles.models import Profile

SENDABLE_PURPOSES = ("info", "execution", "co_execution", "control")


def send_document(user, document, profile_ids, purpose="info"):
    """Put the document into the inbox of each profile (same organization). Idempotent."""
    if purpose not in SENDABLE_PURPOSES:
        raise ServiceError(_("Invalid purpose."))
    if not can_manage(user, document):
        raise ServiceError(_("You cannot send this document."), status=403)
    if document.status in ("draft", "cancelled"):
        raise ServiceError(_("This document cannot be sent."))

    ids = {int(pk) for pk in profile_ids if str(pk).isdigit()}
    profiles = list(Profile.objects.filter(pk__in=ids, organization_id=document.organization_id))
    if not profiles:
        raise ServiceError(_("Choose at least one employee."))

    actor = get_profile(user)
    with transaction.atomic():
        existing = set(
            DocumentRecipient.objects.filter(document=document, purpose=purpose, profile__in=profiles)
            .values_list("profile_id", flat=True)
        )
        new = [p for p in profiles if p.pk not in existing]
        DocumentRecipient.objects.bulk_create(
            [DocumentRecipient(document=document, profile=p, purpose=purpose, sent_by=actor) for p in new],
            ignore_conflicts=True,
        )
        if new:
            DocumentEvent.objects.create(
                document=document, kind="sent", actor=actor, actor_user=user,
                payload={"purpose": purpose, "profiles": [p.pk for p in new]},
            )
            for p in new:
                notify(p, _("New document %(code)s") % {"code": document.reg_code}, document.summary[:200], document)
    return len(new)


def mark_seen(document, profile):
    """First view of the document by a recipient. Returns how many inbox rows changed."""
    if profile is None:
        return 0
    now = timezone.now()
    changed = DocumentRecipient.objects.filter(
        document=document, profile=profile, first_seen_at__isnull=True,
    ).update(first_seen_at=now)
    if changed:
        DocumentEvent.objects.create(document=document, kind="seen", actor=profile)
    return changed


def acknowledge(user, document):
    """Recipient confirms they have read an informational document."""
    profile = get_profile(user)
    if profile is None:
        raise ServiceError(_("Your user does not have a profile."), status=403)
    mine = DocumentRecipient.objects.filter(document=document, profile=profile)
    if not mine.exists():
        raise ServiceError(_("This document was not sent to you."), status=403)
    now = timezone.now()
    mine.filter(first_seen_at__isnull=True).update(first_seen_at=now)
    changed = mine.filter(acknowledged_at__isnull=True).update(acknowledged_at=now)
    if changed:
        DocumentEvent.objects.create(document=document, kind="acknowledged", actor=profile, actor_user=user)
    return changed
