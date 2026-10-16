"""Internal chat ("Muloqot"): direct conversations between employees."""
import uuid
from pathlib import Path

from django.db import models
from django.utils.translation import gettext_lazy as _

from documents.storage import private_storage


def chat_file_path(instance, filename):
    from django.utils import timezone

    return f"chat/{timezone.now():%Y/%m}/{uuid.uuid4().hex}{Path(filename).suffix.lower()}"


class Conversation(models.Model):
    KIND_CHOICES = (("direct", _("Direct")), ("group", _("Group")), ("document", _("Document")))

    kind = models.CharField(max_length=10, choices=KIND_CHOICES, default="direct")
    title = models.CharField(max_length=255, blank=True)
    document = models.ForeignKey("documents.Document", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    direct_key = models.CharField(max_length=40, blank=True, help_text="'<min>-<max>' profile ids for direct chats.")
    created_by = models.ForeignKey("profiles.Profile", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    created = models.DateTimeField(auto_now_add=True)
    last_message_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-last_message_at", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["direct_key"], condition=models.Q(kind="direct"), name="uniq_direct_chat"),
        ]


class ConversationMember(models.Model):
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="members")
    profile = models.ForeignKey("profiles.Profile", on_delete=models.CASCADE, related_name="chat_memberships")
    last_read_message_id = models.PositiveBigIntegerField(default=0)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["conversation", "profile"], name="uniq_chat_member")]


class Message(models.Model):
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    author = models.ForeignKey("profiles.Profile", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    body = models.TextField(blank=True)
    file = models.FileField(storage=private_storage, upload_to=chat_file_path, max_length=255, blank=True)
    original_name = models.CharField(max_length=255, blank=True)
    size = models.PositiveIntegerField(default=0)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        indexes = [models.Index(fields=["conversation", "id"])]
