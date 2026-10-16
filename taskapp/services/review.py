"""Approve or reject a task that is in review.

Permission checks stay in the views (they depend on the request); these
functions own the state change, coins, comments and notifications.
"""
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from notifications.services import create_notification
from taskapp.models import Task, TaskAssignment, TaskComment
from taskapp.signals import task_completed, task_review_rejected


LEADER_REWARD = 25
ASSIGNEE_REWARD = 20


class TaskReviewError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.message = message
        self.status = status


def _notify_on_commit(profile, title, body):
    transaction.on_commit(
        lambda: create_notification(profile=profile, title=title, body=body, kind="task")
    )


def complete_task(task, actor=None):
    """Mark a reviewed task completed and award coins. Returns {"leader": bool, "assignees": int}."""
    from home.rewards import award_coins

    if task.status == "completed":
        raise TaskReviewError(_("Task is already completed."))
    if task.status == "cancelled":
        raise TaskReviewError(_("Cancelled task cannot be completed."))
    if task.status != "review":
        raise TaskReviewError(_("Only tasks in review can be completed."))

    awarded = {"leader": False, "assignees": 0}

    with transaction.atomic():
        task.status = "completed"
        task.completed_at = timezone.now()
        if task.task_leader:
            task.completed_by = task.task_leader
        task.save(update_fields=["status", "completed_at", "completed_by", "updated"])

        if task.task_leader:
            award_coins(profile=task.task_leader, amount=LEADER_REWARD, reason="Task completed as leader", task=task)
            _notify_on_commit(
                task.task_leader,
                "Task completed as leader",
                f'Task "{task.title}" passed review. You received {LEADER_REWARD} coins as the task leader.',
            )
            awarded["leader"] = True

        done_assignments = task.assignments.filter(status="done").select_related("profile", "profile__user")
        if task.task_leader_id:
            done_assignments = done_assignments.exclude(profile_id=task.task_leader_id)

        for assignment in done_assignments:
            award_coins(profile=assignment.profile, amount=ASSIGNEE_REWARD, reason="Task completed as assignee", task=task)
            _notify_on_commit(
                assignment.profile,
                "Task completed",
                f'Task "{task.title}" passed review. You received {ASSIGNEE_REWARD} coins.',
            )
            awarded["assignees"] += 1

        transaction.on_commit(lambda: task_completed.send(sender=Task, task=task, actor=actor))

    return awarded


def reject_task_review(task, actor, comment):
    """Send a reviewed task back to in progress with an admin comment."""
    comment = (comment or "").strip()
    if task.status != "review":
        raise TaskReviewError(_("Only tasks in review can be rejected."))
    if not comment:
        raise TaskReviewError(_("Reject comment is required."))

    with transaction.atomic():
        Task.objects.filter(pk=task.pk).update(status="in_progress", updated=timezone.now())
        task.refresh_from_db()

        TaskAssignment.objects.filter(task=task, status="done").update(status="in_progress")

        TaskComment.objects.create(
            task=task,
            body=f"Review rejected by admin:\n{comment}",
            by_admin=True,
            author=actor,
        )

        for assignment in TaskAssignment.objects.filter(task=task).select_related("profile"):
            _notify_on_commit(
                assignment.profile,
                "Task review rejected",
                f'Task "{task.title}" did not pass review and was moved back to in progress.',
            )

        transaction.on_commit(lambda: task_review_rejected.send(sender=Task, task=task, actor=actor))

    return task
