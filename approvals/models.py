"""Approval routes and signatures for outgoing and internal documents.

A route is a list of steps. Approval steps run first, grouped by `order`
(steps with the same order run in parallel); signing steps run after all
approvals. Signatures are produced by a pluggable backend (see signing/).
"""
from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

ROUTE_STATUS_CHOICES = (
    ("draft", _("Draft")),
    ("in_progress", _("In Progress")),
    ("approved", _("Approved")),
    ("partially_approved", _("Partially approved")),
    ("rejected", _("Rejected")),
    ("cancelled", _("Cancelled")),
)

STEP_KIND_CHOICES = (
    ("approve", _("Approval")),
    ("sign", _("Signing")),
)

STEP_STATUS_CHOICES = (
    ("waiting", _("Waiting")),
    ("pending", _("Pending decision")),
    ("approved", _("Approved")),
    ("approved_with_remarks", _("Approved with remarks")),
    ("rejected", _("Rejected")),
    ("signed", _("Signed")),
    ("cancelled", _("Cancelled")),
)

DECIDED_STATUSES = ("approved", "approved_with_remarks", "rejected", "signed")


class ApprovalRoute(models.Model):
    document = models.OneToOneField("documents.Document", on_delete=models.CASCADE, related_name="approval_route")
    created_by = models.ForeignKey("profiles.Profile", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    status = models.CharField(max_length=20, choices=ROUTE_STATUS_CHOICES, default="draft")
    round = models.PositiveSmallIntegerField(default=0, help_text="Increases every time the route is (re)started.")
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.document} · {self.get_status_display()}"


class ApprovalStep(models.Model):
    route = models.ForeignKey(ApprovalRoute, on_delete=models.CASCADE, related_name="steps")
    profile = models.ForeignKey("profiles.Profile", on_delete=models.CASCADE, related_name="approval_steps")
    order = models.PositiveSmallIntegerField(default=1)
    kind = models.CharField(max_length=10, choices=STEP_KIND_CHOICES, default="approve")
    is_strict = models.BooleanField(default=False, help_text="A rejection on this step stops the whole route.")
    status = models.CharField(max_length=25, choices=STEP_STATUS_CHOICES, default="waiting")
    comment = models.TextField(blank=True)
    activated_at = models.DateTimeField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["kind", "order", "id"]  # "approve" < "sign"
        indexes = [models.Index(fields=["profile", "kind", "status"])]

    def __str__(self):
        return f"{self.route.document} · {self.profile} · {self.kind} {self.status}"


class Signature(models.Model):
    step = models.OneToOneField(ApprovalStep, on_delete=models.CASCADE, related_name="signature")
    document = models.ForeignKey("documents.Document", on_delete=models.CASCADE, related_name="signatures")
    file = models.ForeignKey("documents.DocumentFile", on_delete=models.PROTECT, related_name="signatures")
    signer = models.ForeignKey("profiles.Profile", on_delete=models.PROTECT, related_name="signatures")
    signer_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    backend = models.CharField(max_length=120)
    content_sha256 = models.CharField(max_length=64)
    signature_data = models.TextField()
    certificate_info = models.JSONField(default=dict, blank=True)
    is_legal = models.BooleanField(default=False, help_text="False for the development stub backend.")
    signed_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.document} signed by {self.signer}"


class PlannedDelivery(models.Model):
    """Who receives an internal document once it is signed."""

    document = models.ForeignKey("documents.Document", on_delete=models.CASCADE, related_name="planned_deliveries")
    profile = models.ForeignKey("profiles.Profile", on_delete=models.CASCADE, related_name="+")
    purpose = models.CharField(max_length=20, default="info")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["document", "profile", "purpose"], name="uniq_planned_delivery")]
