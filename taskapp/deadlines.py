"""Deadline filters shared by the home counters and the task list APIs.

A task's deadline is its extended date when set, otherwise its due date.
Deadline filters only look at open work: tasks that are new or in progress
(and, for assignments, not yet submitted by the assignee). The "late"
filter is the exception: completed tasks closed after their deadline.
"""
from datetime import timedelta

from django.db.models import Count, F, Q
from django.db.models.functions import Coalesce, TruncDate
from django.utils import timezone


OPEN_TASK_STATUSES = ["new", "in_progress"]
ACTIVE_TASK_STATUSES = ["new", "in_progress", "review"]
WITHIN_DAYS = 10

DUE_FILTERS = ("overdue", "today", "1", "2", "3", "10", "none", "late")


def annotate_end_date(queryset, prefix=""):
    return queryset.annotate(end_date=Coalesce(f"{prefix}extended_date", f"{prefix}due_date"))


def annotate_completed_day(queryset, prefix=""):
    return queryset.annotate(completed_day=TruncDate(f"{prefix}completed_at"))


def late_q(prefix=""):
    """Completed after the deadline. Needs `end_date` and `completed_day` annotations."""
    return Q(**{f"{prefix}status": "completed"}) & Q(end_date__isnull=False, completed_day__gt=F("end_date"))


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
    if due == "late":
        return annotate_completed_day(annotate_end_date(tasks)).filter(late_q())
    statuses = ACTIVE_TASK_STATUSES if due == "none" else OPEN_TASK_STATUSES
    return annotate_end_date(tasks).filter(due_q(due), status__in=statuses)


def filter_assignments_by_due(assignments, due):
    if due not in DUE_FILTERS:
        return assignments
    if due == "late":
        return annotate_completed_day(annotate_end_date(assignments, "task__"), "task__").filter(late_q("task__"))
    statuses = ACTIVE_TASK_STATUSES if due == "none" else OPEN_TASK_STATUSES
    return (
        annotate_end_date(assignments, "task__")
        .filter(due_q(due), task__status__in=statuses)
        .exclude(status="done")
    )


def task_tab_counts(tasks, today=None):
    """Counts for the status tabs above the task list; each matches its list filter."""
    qs = annotate_completed_day(annotate_end_date(tasks.order_by()))
    open_q = Q(status__in=OPEN_TASK_STATUSES)
    return qs.aggregate(
        all=Count("id", distinct=True),
        new=Count("id", filter=Q(status="new"), distinct=True),
        in_progress=Count("id", filter=Q(status="in_progress"), distinct=True),
        overdue=Count("id", filter=open_q & due_q("overdue", today), distinct=True),
        review=Count("id", filter=Q(status="review"), distinct=True),
        completed=Count("id", filter=Q(status="completed"), distinct=True),
        late=Count("id", filter=late_q(), distinct=True),
        cancelled=Count("id", filter=Q(status="cancelled"), distinct=True),
    )


def assignment_tab_counts(assignments, today=None):
    """Counts for the status tabs above "My tasks"; each matches its list filter."""
    qs = annotate_completed_day(annotate_end_date(assignments.order_by(), "task__"), "task__")
    open_q = Q(task__status__in=OPEN_TASK_STATUSES) & ~Q(status="done")
    return qs.aggregate(
        all=Count("id", distinct=True),
        assigned=Count("id", filter=Q(status="assigned"), distinct=True),
        accepted=Count("id", filter=Q(status="accepted"), distinct=True),
        in_progress=Count("id", filter=Q(status="in_progress"), distinct=True),
        overdue=Count("id", filter=open_q & due_q("overdue", today), distinct=True),
        done=Count("id", filter=Q(status="done"), distinct=True),
        late=Count("id", filter=late_q("task__"), distinct=True),
    )
