import logging

from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from .client import OneFaceError, unreport_account
from .models import OneFaceLink

log = logging.getLogger(__name__)


@receiver(post_delete, sender=OneFaceLink)
def remove_from_oneface(sender, instance, **kwargs):
    """Link removed (or its user deleted): drop the 'Open as …' button on one-face too."""
    sub, user_id = instance.sub, instance.user_id

    def send():
        try:
            unreport_account(sub, user_id)
        except OneFaceError as e:
            log.warning("one-face: could not remove account %s of #%s: %s", user_id, sub, e)

    transaction.on_commit(send)
