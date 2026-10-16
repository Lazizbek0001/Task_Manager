"""Electronic document management: registration, files, distribution, audit.

Resolutions (phase 2), approvals (phase 3) and appeals (phase 4) build on these.
"""
import uuid
from pathlib import Path

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from documents.search import normalize
from documents.storage import private_storage


DIRECTION_CHOICES = (
    ("incoming", _("Incoming")),
    ("outgoing", _("Outgoing")),
    ("internal", _("Internal")),
    ("appeal", _("Appeal")),
)

STATUS_CHOICES = (
    ("draft", _("Draft")),
    ("registered", _("Registered")),
    ("on_approval", _("On approval")),
    ("on_signing", _("On signing")),
    ("sent", _("Sent")),
    ("archived", _("Archived")),
    ("cancelled", _("Cancelled")),
)

EXECUTION_STATUS_CHOICES = (
    ("none", _("Not for execution")),
    ("awaiting_resolution", _("Awaiting resolution")),
    ("in_progress", _("In Progress")),
    ("on_review", _("On review")),
    ("rework", _("Sent for rework")),
    ("completed", _("Completed")),
    ("completed_late", _("Completed late")),
)

DELIVERY_CHOICES = (
    ("edo", _("Electronic")),
    ("email", _("E-mail")),
    ("post", _("Post")),
    ("courier", _("Courier")),
    ("hand", _("By hand")),
)

PURPOSE_CHOICES = (
    ("execution", _("For execution")),
    ("co_execution", _("Co-execution")),
    ("info", _("For information")),
    ("control", _("For control")),
)


class DocumentType(models.Model):
    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.CASCADE, null=True, blank=True,
        related_name="document_types", help_text="Empty = available to every organization.",
    )
    name = models.CharField(max_length=120)
    code = models.SlugField(max_length=40)
    is_active = models.BooleanField(default=True)
    order = models.PositiveSmallIntegerField(default=100)

    class Meta:
        ordering = ["order", "name"]
        constraints = [models.UniqueConstraint(fields=["organization", "code"], name="uniq_doc_type_code")]

    def __str__(self):
        return self.name


class Correspondent(models.Model):
    """External sender or recipient organization."""

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="correspondents")
    name = models.CharField(max_length=255)
    inn = models.CharField(max_length=20, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["organization", "name"], name="uniq_correspondent_name")]

    def __str__(self):
        return self.name


class Hashtag(models.Model):
    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.CASCADE, null=True, blank=True, related_name="hashtags",
    )
    name = models.CharField(max_length=80)
    color = models.CharField(max_length=7, default="#6d72f6")

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["organization", "name"], name="uniq_hashtag_name")]

    def __str__(self):
        return self.name


class RegistrationJournal(models.Model):
    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="journals")
    direction = models.CharField(max_length=20, choices=DIRECTION_CHOICES)
    year = models.PositiveSmallIntegerField()
    prefix = models.CharField(max_length=20, blank=True)
    next_number = models.PositiveIntegerField(default=1)

    class Meta:
        ordering = ["-year", "direction"]
        constraints = [
            models.UniqueConstraint(fields=["organization", "direction", "year"], name="uniq_journal_per_year"),
        ]

    def __str__(self):
        return f"{self.organization} · {self.get_direction_display()} · {self.year}"


class Document(models.Model):
    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="documents")
    branch = models.ForeignKey(
        "organizations.Branch", on_delete=models.SET_NULL, null=True, blank=True, related_name="documents",
    )
    direction = models.CharField(max_length=20, choices=DIRECTION_CHOICES)
    doc_type = models.ForeignKey(DocumentType, on_delete=models.PROTECT, related_name="documents")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="draft")
    execution_status = models.CharField(max_length=20, choices=EXECUTION_STATUS_CHOICES, default="none")

    journal = models.ForeignKey(RegistrationJournal, on_delete=models.PROTECT, null=True, blank=True, related_name="documents")
    reg_number = models.PositiveIntegerField(null=True, blank=True)
    reg_code = models.CharField(max_length=60, blank=True)
    reg_date = models.DateField(null=True, blank=True)

    outgoing_number = models.CharField(max_length=60, blank=True)
    outgoing_date = models.DateField(null=True, blank=True)
    correspondent = models.ForeignKey(Correspondent, on_delete=models.SET_NULL, null=True, blank=True, related_name="documents")
    signed_by_text = models.CharField(max_length=255, blank=True)

    summary = models.CharField(max_length=1000)
    body = models.TextField(blank=True)
    pages = models.PositiveSmallIntegerField(null=True, blank=True)
    delivery_method = models.CharField(max_length=20, choices=DELIVERY_CHOICES, default="edo")

    control_due_date = models.DateField(null=True, blank=True)
    is_controlled = models.BooleanField(default=False)
    is_special_control = models.BooleanField(default=False)

    reply_to = models.ForeignKey("self", on_delete=models.SET_NULL, null=True, blank=True, related_name="replies")
    target_organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
        help_text="Outgoing: recipient organization inside the system.",
    )
    source_document = models.ForeignKey(
        "self", on_delete=models.SET_NULL, null=True, blank=True, related_name="delivered_copies",
        help_text="Incoming copy: the outgoing document it was delivered from.",
    )
    hashtags = models.ManyToManyField(Hashtag, blank=True, related_name="documents")
    search_text = models.TextField(blank=True, editable=False)

    created_by = models.ForeignKey(
        "profiles.Profile", on_delete=models.SET_NULL, null=True, blank=True, related_name="created_documents",
    )
    created_by_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
    )
    registered_by = models.ForeignKey(
        "profiles.Profile", on_delete=models.SET_NULL, null=True, blank=True, related_name="registered_documents",
    )
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-reg_date", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["journal", "reg_number"], condition=Q(reg_number__isnull=False), name="uniq_reg_number",
            ),
        ]
        indexes = [
            models.Index(fields=["organization", "direction", "status"]),
            models.Index(fields=["organization", "reg_date"]),
            models.Index(fields=["execution_status", "control_due_date"]),
        ]

    def __str__(self):
        return f"{self.reg_code or _('Draft')} — {self.summary[:60]}"

    def rebuild_search_text(self):
        parts = [
            self.reg_code, self.outgoing_number, self.summary, self.body, self.signed_by_text,
            self.correspondent.name if self.correspondent_id else "",
        ]
        self.search_text = normalize(" ".join(p for p in parts if p))

    def save(self, *args, **kwargs):
        self.rebuild_search_text()
        update_fields = kwargs.get("update_fields")
        if update_fields is not None and "search_text" not in update_fields:
            kwargs["update_fields"] = list(update_fields) + ["search_text"]
        super().save(*args, **kwargs)


def document_file_path(instance, filename):
    """Random stored name; the original name is kept in DocumentFile.original_name."""
    from django.utils import timezone

    ext = Path(filename).suffix.lower()
    return f"documents/{timezone.now():%Y/%m}/{uuid.uuid4().hex}{ext}"


class DocumentFile(models.Model):
    ROLE_CHOICES = (
        ("main", _("Main file")),
        ("attachment", _("Attachment")),
        ("resolution_scan", _("Resolution scan")),
    )

    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="files")
    file = models.FileField(storage=private_storage, upload_to=document_file_path, max_length=255)
    original_name = models.CharField(max_length=255)
    size = models.PositiveIntegerField()
    sha256 = models.CharField(max_length=64)
    content_type = models.CharField(max_length=120, blank=True)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default="attachment")
    version = models.PositiveSmallIntegerField(default=1)
    is_locked = models.BooleanField(default=False)
    uploaded_by = models.ForeignKey("profiles.Profile", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    uploaded_by_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    uploaded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["role", "id"]

    def __str__(self):
        return self.original_name


class DocumentRecipient(models.Model):
    """A document in someone's inbox, with a purpose and read tracking."""

    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="recipients")
    profile = models.ForeignKey("profiles.Profile", on_delete=models.CASCADE, related_name="document_inbox")
    purpose = models.CharField(max_length=20, choices=PURPOSE_CHOICES)
    sent_by = models.ForeignKey("profiles.Profile", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    sent_at = models.DateTimeField(auto_now_add=True)
    first_seen_at = models.DateTimeField(null=True, blank=True)
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    resolution = models.ForeignKey(
        "documents.Resolution", on_delete=models.SET_NULL, null=True, blank=True, related_name="recipients",
    )

    class Meta:
        ordering = ["-sent_at"]
        constraints = [
            models.UniqueConstraint(fields=["document", "profile", "purpose"], name="uniq_recipient_purpose"),
        ]
        indexes = [
            models.Index(fields=["profile", "purpose", "first_seen_at"]),
            models.Index(fields=["profile", "sent_at"]),
        ]

    def __str__(self):
        return f"{self.document} → {self.profile} ({self.purpose})"


class DocumentEvent(models.Model):
    KIND_CHOICES = (
        ("registered", _("Registered")),
        ("updated", _("Updated")),
        ("file_added", _("File added")),
        ("sent", _("Sent")),
        ("seen", _("Viewed")),
        ("acknowledged", _("Acknowledged")),
        ("cancelled", _("Cancelled")),
        ("resolution", _("Resolution")),
        ("accepted", _("Execution accepted")),
        ("rework", _("Sent for rework")),
        ("retaken", _("Re-taken under control")),
        ("uncontrolled", _("Removed from control")),
        ("route_started", _("Sent for approval")),
        ("approved", _("Approved")),
        ("approved_with_remarks", _("Approved with remarks")),
        ("rejected", _("Rejected")),
        ("signed", _("Signed")),
        ("route_cancelled", _("Approval cancelled")),
        ("delivered", _("Delivered")),
        ("personal_data_viewed", _("Personal data viewed")),
    )

    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="events")
    kind = models.CharField(max_length=30, choices=KIND_CHOICES)
    actor = models.ForeignKey("profiles.Profile", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    actor_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    payload = models.JSONField(default=dict, blank=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created", "id"]
        indexes = [models.Index(fields=["document", "created"])]


class EdoCapability(models.Model):
    """Document-flow duties, separate from Profile.role (organization admins have all of them)."""

    profile = models.OneToOneField("profiles.Profile", on_delete=models.CASCADE, related_name="edo")
    is_registrar = models.BooleanField(default=False, help_text="Registers incoming and outgoing documents.")
    is_head = models.BooleanField(default=False, help_text="Writes resolutions.")
    is_controller = models.BooleanField(default=False, help_text="Accepts or returns executed documents.")
    can_sign = models.BooleanField(default=False)

    def __str__(self):
        return str(self.profile)


RESOLUTION_STATUS_CHOICES = (
    ("active", _("In Progress")),
    ("on_review", _("On review")),
    ("rework", _("Sent for rework")),
    ("completed", _("Completed")),
    ("cancelled", _("Cancelled")),
)


class Resolution(models.Model):
    """A head's instruction on a document. Each resolution drives one taskapp.Task,
    so deadlines, calendar, statistics and coins work for documents automatically."""

    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="resolutions")
    parent = models.ForeignKey("self", on_delete=models.CASCADE, null=True, blank=True, related_name="children")
    author = models.ForeignKey("profiles.Profile", on_delete=models.SET_NULL, null=True, blank=True, related_name="authored_resolutions")
    author_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    text = models.TextField()
    due_date = models.DateField(null=True, blank=True)
    responsible = models.ForeignKey("profiles.Profile", on_delete=models.PROTECT, related_name="responsible_resolutions")
    co_executors = models.ManyToManyField("profiles.Profile", blank=True, related_name="co_executed_resolutions")
    controller = models.ForeignKey("profiles.Profile", on_delete=models.SET_NULL, null=True, blank=True, related_name="controlled_resolutions")
    task = models.OneToOneField("taskapp.Task", on_delete=models.SET_NULL, null=True, blank=True, related_name="resolution")
    status = models.CharField(max_length=20, choices=RESOLUTION_STATUS_CHOICES, default="active")
    is_controlled = models.BooleanField(default=True)
    rework_count = models.PositiveSmallIntegerField(default=0)
    retaken_count = models.PositiveSmallIntegerField(default=0)
    created = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created", "id"]
        indexes = [models.Index(fields=["document", "status"])]

    def __str__(self):
        return f"{self.document} · {self.responsible}"

    @property
    def end_date(self):
        if self.task_id and self.task.extended_date:
            return self.task.extended_date
        return self.task.due_date if self.task_id else self.due_date


class AppealDetails(models.Model):
    """Citizen appeal data attached to a document with direction "appeal"."""

    TYPE_CHOICES = (
        ("application", _("Application")),
        ("proposal", _("Proposal")),
        ("complaint", _("Complaint")),
    )
    CHANNEL_CHOICES = (
        ("portal", _("Online portal")),
        ("written", _("Written")),
        ("oral", _("Oral reception")),
        ("phone", _("Phone")),
        ("virtual", _("Virtual reception")),
    )

    document = models.OneToOneField(Document, on_delete=models.CASCADE, related_name="appeal")
    applicant_full_name = models.CharField(max_length=255)
    applicant_pin = models.CharField(max_length=14, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    address = models.CharField(max_length=500, blank=True)
    appeal_type = models.CharField(max_length=20, choices=TYPE_CHOICES, default="application")
    channel = models.CharField(max_length=20, choices=CHANNEL_CHOICES, default="written")
    legal_due_date = models.DateField()
    answered_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.document} · {self.applicant_full_name}"

    @staticmethod
    def mask(value, keep=3):
        value = value or ""
        return value if len(value) <= keep else "•" * (len(value) - keep) + value[-keep:]

    @property
    def masked_pin(self):
        return self.mask(self.applicant_pin, 4)

    @property
    def masked_phone(self):
        return self.mask(self.phone, 2)
