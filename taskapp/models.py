from django.core.exceptions import PermissionDenied, ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _
from django.utils import timezone

from organizations.models import Organization, Branch
from profiles.models import Profile


TASK_STATUS_CHOICES = (
    ("new", _("New")),
    ("in_progress", _("In Progress")),
    ("review", _("Review")),
    ("completed", _("Completed")),
    ("cancelled", _("Cancelled")),
)

TASK_PRIORITY_CHOICES = (
    ("low", _("Low")),
    ("normal", _("Normal")),
    ("high", _("High")),
    ("urgent", _("Urgent")),
)

ASSIGNMENT_STATUS_CHOICES = (
    ("assigned", _("Assigned")),
    ("accepted", _("Accepted")),
    ("in_progress", _("In Progress")),
    ("done", _("Done")),
)


class Task(models.Model):
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="tasks",
    )

    branch = models.ForeignKey(
        Branch,
        on_delete=models.SET_NULL,
        related_name="tasks",
        null=True,
        blank=True,
    )

    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)

    created_by = models.ForeignKey(
        Profile,
        on_delete=models.SET_NULL,
        related_name="created_tasks",
        null=True,
        blank=True,
    )

    task_leader = models.ForeignKey(
        Profile,
        on_delete=models.SET_NULL,
        related_name="leading_tasks",
        null=True,
        blank=True,
        help_text="Only this user can finish the whole task.",
    )

    assignees = models.ManyToManyField(
        Profile,
        through="TaskAssignment",
        through_fields=("task", "profile"),
        related_name="assigned_tasks",
        blank=True,
    )

    status = models.CharField(
        max_length=20,
        choices=TASK_STATUS_CHOICES,
        default="new",
    )

    priority = models.CharField(
        max_length=20,
        choices=TASK_PRIORITY_CHOICES,
        default="normal",
    )

    start_date = models.DateField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True)
    extended_date = models.DateField(null=True, blank=True)

    completed_at = models.DateTimeField(null=True, blank=True)

    completed_by = models.ForeignKey(
        Profile,
        on_delete=models.SET_NULL,
        related_name="completed_tasks",
        null=True,
        blank=True,
    )

    cancelled_at = models.DateTimeField(null=True, blank=True)

    cancelled_by = models.ForeignKey(
        Profile,
        on_delete=models.SET_NULL,
        related_name="cancelled_tasks",
        null=True,
        blank=True,
    )

    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created"]
        verbose_name = "Task"
        verbose_name_plural = "Tasks"

    def __str__(self):
        return self.title

    def clean(self):
        if self.branch and self.branch.organization_id != self.organization_id:
            raise ValidationError(
                "Selected branch does not belong to the selected organization."
            )

        if self.task_leader:
            if self.task_leader.organization_id != self.organization_id:
                raise ValidationError(
                    "Task leader must belong to the same organization as the task."
                )

            if self.branch and self.task_leader.branch_id != self.branch_id:
                raise ValidationError(
                    "Task leader must belong to the same branch as the task."
                )

        if self.start_date and self.due_date and self.start_date > self.due_date:
            raise ValidationError("Start date cannot be after due date.")

    @property
    def is_completed(self):
        return self.status == "completed"

    @property
    def is_cancelled(self):
        return self.status == "cancelled"

    def can_be_finished_by(self, profile):
        return self.task_leader_id == profile.id

    def finish(self, profile):
        if not self.can_be_finished_by(profile):
            raise PermissionDenied("Only the task leader can finish this task.")

        if self.status == "cancelled":
            raise ValidationError("Cancelled task cannot be completed.")

        self.status = "completed"
        self.completed_at = timezone.now()
        self.completed_by = profile

        self.save(
            update_fields=[
                "status",
                "completed_at",
                "completed_by",
                "updated",
            ]
        )

    def cancel(self, profile):
        self.status = "cancelled"
        self.cancelled_at = timezone.now()
        self.cancelled_by = profile

        self.save(
            update_fields=[
                "status",
                "cancelled_at",
                "cancelled_by",
                "updated",
            ]
        )


class TaskAssignment(models.Model):
    task = models.ForeignKey(
        Task,
        on_delete=models.CASCADE,
        related_name="assignments",
    )

    profile = models.ForeignKey(
        Profile,
        on_delete=models.CASCADE,
        related_name="task_assignments",
    )

    assigned_by = models.ForeignKey(
        Profile,
        on_delete=models.SET_NULL,
        related_name="given_task_assignments",
        null=True,
        blank=True,
    )

    status = models.CharField(
        max_length=20,
        choices=ASSIGNMENT_STATUS_CHOICES,
        default="assigned",
    )

    accepted_at = models.DateTimeField(null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    done_at = models.DateTimeField(null=True, blank=True)

    assigned_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-assigned_at"]
        unique_together = ("task", "profile")
        verbose_name = "Task Assignment"
        verbose_name_plural = "Task Assignments"

    def __str__(self):
        return f"{self.task.title} -> {self.profile.full_name}"

    def clean(self):
        if self.profile.organization_id != self.task.organization_id:
            raise ValidationError(
                "Assigned profile must belong to the same organization as the task."
            )

        if self.task.branch and self.profile.branch_id != self.task.branch_id:
            raise ValidationError(
                "Assigned profile must belong to the same branch as the task."
            )

    def accept(self):
        if self.task.status in ["completed", "cancelled"]:
            raise ValidationError("You cannot accept a completed or cancelled task.")

        self.status = "accepted"
        self.accepted_at = timezone.now()

        self.save(
            update_fields=[
                "status",
                "accepted_at",
            ]
        )

    def start(self):
        if self.task.status in ["completed", "cancelled"]:
            raise ValidationError("You cannot start a completed or cancelled task.")

        if self.status == "assigned":
            self.accepted_at = timezone.now()

        self.status = "in_progress"
        self.started_at = timezone.now()

        self.save(
            update_fields=[
                "status",
                "accepted_at",
                "started_at",
            ]
        )

        if self.task.status == "new":
            self.task.status = "in_progress"
            self.task.save(update_fields=["status", "updated"])

    def mark_done(self):
        if self.task.status in ["completed", "cancelled"]:
            raise ValidationError("You cannot update a completed or cancelled task.")

        if self.status == "assigned":
            self.accepted_at = timezone.now()

        if not self.started_at:
            self.started_at = timezone.now()

        self.status = "done"
        self.done_at = timezone.now()

        self.save(
            update_fields=[
                "status",
                "accepted_at",
                "started_at",
                "done_at",
            ]
        )

        self.task.status = "review"
        self.task.save(update_fields=["status", "updated"])


class TaskComment(models.Model):
    task = models.ForeignKey(
        Task,
        on_delete=models.CASCADE,
        related_name="comments",
    )

    by_admin = models.BooleanField(default=False)

    author = models.ForeignKey(
        Profile,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="task_comments",
    )

    body = models.TextField()

    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created"]
        verbose_name = "Task Comment"
        verbose_name_plural = "Task Comments"

    def __str__(self):
        return f"Comment on {self.task.title}"


class TaskAttachment(models.Model):
    task = models.ForeignKey(
        Task,
        on_delete=models.CASCADE,
        related_name="attachments",
    )

    file = models.FileField(upload_to="task_attachments/")

    uploaded_by = models.ForeignKey(
        Profile,
        on_delete=models.SET_NULL,
        related_name="uploaded_task_attachments",
        null=True,
        blank=True,
    )

    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-uploaded_at"]
        verbose_name = "Task Attachment"
        verbose_name_plural = "Task Attachments"

    def __str__(self):
        return self.file.name
    


from django.db import models
from django.utils import timezone


class TaskAIReview(models.Model):
    ACTION_CHOICES = (
        ("complete", _("Complete")),
        ("reject", _("Reject")),
        ("needs_more_info", _("Needs More Info")),
        ("error", _("Error")),
    )

    task = models.ForeignKey(
        "taskapp.Task",
        on_delete=models.CASCADE,
        related_name="ai_reviews",
    )

    model_used = models.CharField(max_length=120)
    recommended_action = models.CharField(
        max_length=30,
        choices=ACTION_CHOICES,
        default="needs_more_info",
    )

    confidence = models.PositiveIntegerField(default=0)

    summary = models.TextField(blank=True)
    reasons = models.JSONField(default=list, blank=True)
    risks = models.JSONField(default=list, blank=True)
    suggested_admin_comment = models.TextField(blank=True)

    raw_response = models.JSONField(default=dict, blank=True)

    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.task_id} - {self.recommended_action} - {self.confidence}%"