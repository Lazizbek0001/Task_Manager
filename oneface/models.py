from django.conf import settings
from django.db import models


class OneFaceLink(models.Model):
    """Ties a local user to a one-face account.

    `sub` is the one-face user ID from the ID token; it never changes, so we match on it.
    One one-face account may be linked to several local users (user A, user B…), and
    the one-face home page lets the person pick which one to open.
    """

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="oneface_links")
    sub = models.CharField(max_length=255, db_index=True)
    # True when Task Manager created this one-face account itself (profile add / sync).
    # Only then does Task Manager keep that account's username and password in sync.
    provisioned = models.BooleanField(default=False)
    linked_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "sub"], name="unique_user_sub")]

    def __str__(self):
        return f"{self.user} ↔ one-face #{self.sub}"


def provisioned_link(user):
    return OneFaceLink.objects.filter(user=user, provisioned=True).first()
