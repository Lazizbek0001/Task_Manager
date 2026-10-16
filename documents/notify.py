"""Document notifications are sent only after the transaction commits, so a
rolled-back action never reaches anyone (including Telegram)."""
from django.db import transaction
from django.urls import reverse

from notifications.services import create_notification


def notify(profile, title, body="", document=None):
    from home.views import build_absolute_site_url

    url = build_absolute_site_url(reverse("edo_document_detail", args=[document.pk])) if document else ""
    transaction.on_commit(
        lambda: create_notification(profile=profile, title=title, body=body, kind="document", url=url)
    )
