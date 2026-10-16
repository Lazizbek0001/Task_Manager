"""Deadline filters shared by the home counters and the task list APIs.

A task's deadline is its extended date when set, otherwise its due date.
Deadline filters only look at open work: tasks that are new or in progress
(and, for assignments, not yet submitted by the assignee).
"""
from datetime import timedelta

from django.db.models import Q
from django.db.models.functions import Coalesce
from django.utils import timezone


OPEN_TASK_STATUSES = ["new", "in_progress"]
ACTIVE_TASK_STATUSES = ["new", "in_progress", "review"]
WITHIN_DAYS = 10

DUE_FILTERS = ("overdue", "today", "1", "2", "3", "10", "none")


def annotate_end_date(queryset, prefix=""):
    return queryset.annotate(end_date=Coalesce(f"{prefix}extended_date", f"{prefix}due_date"))


def due_q(due, today=None):
    """Q on an `end_date` annotation for one of DUE_FILTERS (status not included)."""
    today = today or timezone.localdate()
    if due == "overdue":
        return Q(end_date__lt=today)
    if due == "today":
        return Q(end_date=today)
    if due in ("1", "2", "3"):
        return Q(end_date=today + timedelta(days=int(due)))
    if due == "10":
        return Q(end_date__gte=today, end_date__lte=today + timedelta(days=WITHIN_DAYS))
    if due == "none":
        return Q(end_date__isnull=True)
    return Q()


def filter_tasks_by_due(tasks, due):
    if due not in DUE_FILTERS:
        return tasks
    statuses = ACTIVE_TASK_STATUSES if due == "none" else OPEN_TASK_STATUSES
    return annotate_end_date(tasks).filter(due_q(due), status__in=statuses)


def filter_assignments_by_due(assignments, due):
    if due not in DUE_FILTERS:
        return assignments
    statuses = ACTIVE_TASK_STATUSES if due == "none" else OPEN_TASK_STATUSES
    return (
        annotate_end_date(assignments, "task__")
        .filter(due_q(due), task__status__in=statuses)
        .exclude(status="done")
    )
