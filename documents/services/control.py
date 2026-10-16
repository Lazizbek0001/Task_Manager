"""Execution control: derive resolution and document statuses from their tasks.

recompute_document() is the only place that writes Document.execution_status
and control_due_date; it is idempotent and called after every change.
"""
from django.utils import timezone

from documents.models import Document, Resolution

_TASK_TO_RESOLUTION = {"completed": "completed", "cancelled": "cancelled", "review": "on_review"}


def sync_resolution(resolution):
    """Mirror the task status onto the resolution (rework sticks until the next submission)."""
    task = resolution.task
    if task is None:
        return resolution
    status = _TASK_TO_RESOLUTION.get(task.status)
    if status is None:  # new / in_progress
        status = "rework" if resolution.status == "rework" else "active"
    fields = []
    if status != resolution.status:
        resolution.status = status
        fields.append("status")
    completed_at = task.completed_at if status == "completed" else None
    if completed_at != resolution.completed_at:
        resolution.completed_at = completed_at
        fields.append("completed_at")
    if fields:
        resolution.save(update_fields=fields)
    return resolution


def _is_late(resolution):
    task = resolution.task
    end = task.extended_date or task.due_date
    return bool(end and task.completed_at and timezone.localtime(task.completed_at).date() > end) if task else False


def recompute_document(document):
    resolutions = [
        sync_resolution(r)
        for r in Resolution.objects.filter(document=document).select_related("task")
    ]
    live = [r for r in resolutions if r.status != "cancelled"]

    if not live:
        status = "awaiting_resolution" if document.direction in ("incoming", "appeal") else "none"
        appeal = getattr(document, "appeal", None) if document.direction == "appeal" else None
        due = appeal.legal_due_date if appeal else None
    else:
        open_ = [r for r in live if r.status in ("active", "rework")]
        if open_:
            status = "rework" if any(r.status == "rework" for r in open_) else "in_progress"
        elif any(r.status == "on_review" for r in live):
            status = "on_review"
        else:
            status = "completed_late" if any(_is_late(r) for r in live) else "completed"
        controlled_open = [r for r in live if r.is_controlled and r.status in ("active", "rework", "on_review")]
        ends = [r.end_date for r in controlled_open if r.end_date]
        due = min(ends) if ends else None

    is_controlled = any(r.is_controlled for r in live) or (not live and document.direction == "appeal")
    if (document.execution_status, document.control_due_date, document.is_controlled) != (status, due, is_controlled):
        Document.objects.filter(pk=document.pk).update(
            execution_status=status, control_due_date=due, is_controlled=is_controlled,
        )
        document.execution_status, document.control_due_date, document.is_controlled = status, due, is_controlled
    return document
