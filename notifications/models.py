import random

from django.db import models
from django.utils.translation import gettext_lazy as _
from django.utils import timezone

from profiles.models import Profile


def generate_link_code():
    return str(random.randint(100000, 999999))


class Notification(models.Model):
    KIND_CHOICES = (
        ("task", _("Task")),
        ("prize", _("Prize")),
        ("coin", _("Coin")),
        ("system", _("System")),
        ("document", _("Document")),
        ("approval", _("Approval")),
        ("chat", _("Chat")),
    )

    profile = models.ForeignKey(
        Profile,
        on_delete=models.CASCADE,
        related_name="notifications",
    )

    title = models.CharField(max_length=255)
    body = models.TextField(blank=True)

    kind = models.CharField(
        max_length=20,
        choices=KIND_CHOICES,
        default="system",
    )

    url = models.CharField(max_length=500, blank=True)

    is_read = models.BooleanField(default=False)

    sent_to_telegram = models.BooleanField(default=False)
    telegram_error = models.TextField(blank=True)

    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created"]
        indexes = [
            models.Index(fields=["profile", "is_read", "created"]),
            models.Index(fields=["profile", "created"]),
        ]

    def __str__(self):
        return f"{self.profile.full_name} — {self.title}"


class TelegramAccount(models.Model):
    profile = models.OneToOneField(
        Profile,
        on_delete=models.CASCADE,
        related_name="telegram_account",
    )

    telegram_chat_id = models.CharField(
        max_length=64,
        unique=True,
        null=True,
        blank=True,
    )

    telegram_username = models.CharField(max_length=255, blank=True)

    is_linked = models.BooleanField(default=False)

    created = models.DateTimeField(auto_now_add=True)
    linked_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.profile.full_name} Telegram"


class TelegramLinkCode(models.Model):
    profile = models.ForeignKey(
        Profile,
        on_delete=models.CASCADE,
        related_name="telegram_link_codes",
    )

    code = models.CharField(max_length=6, db_index=True)

    is_used = models.BooleanField(default=False)

    created = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()

    class Meta:
        ordering = ["-created"]
        indexes = [
            models.Index(fields=["code", "is_used", "expires_at"]),
        ]

    def __str__(self):
        return f"{self.profile.full_name} — {self.code}"

    @property
    def is_expired(self):
        return timezone.now() >= self.expires_at

    @classmethod
    def create_for_profile(cls, profile, minutes=10):
        cls.objects.filter(
            profile=profile,
            is_used=False,
        ).update(is_used=True)

        return cls.objects.create(
            profile=profile,
            code=generate_link_code(),
            expires_at=timezone.now() + timezone.timedelta(minutes=minutes),
        )