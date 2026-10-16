"""Counters for the signed-in home page (task execution discipline)."""
from datetime import timedelta

from django.db.models import Count, Q
from django.db.models.functions import Coalesce
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _

from notifications.models import Notification
from taskapp.models import Task, TaskAssignment


ACTIVE_TASK_STATUSES = ["new", "in_progress", "review"]
DEADLINE_LIST_SIZE = 6


def _card(key, label, value, url, tone=""):
    return {"key": key, "label": label, "value": value, "url": url, "tone": tone}


def _incoming(profile, today):
    my_tasks_url = reverse("user_tasks")

    assignments = (
        TaskAssignment.objects
        .filter(profile=profile)
        .annotate(end_date=Coalesce("task__extended_date", "task__due_date"))
    )
    open_assignments = assignments.filter(task__status__in=["new", "in_progress"]).exclude(status="done")

    counts = open_assignments.aggregate(
        assigned=Count("id", filter=Q(status="assigned")),
        accepted=Count("id", filter=Q(status="accepted")),
        in_progress=Count("id", filter=Q(status="in_progress")),
        overdue=Count("id", filter=Q(end_date__lt=today)),
        due_today=Count("id", filter=Q(end_date=today)),
        due_1=Count("id", filter=Q(end_date=today + timedelta(days=1))),
        due_2=Count("id", filter=Q(end_date=today + timedelta(days=2))),
        due_3=Count("id", filter=Q(end_date=today + timedelta(days=3))),
        on_time=Count("id", filter=Q(end_date__gte=today) | Q(end_date__isnull=True)),
    )
    on_review = assignments.filter(Q(status="done") | Q(task__status="review")).exclude(
        task__status__in=["completed", "cancelled"]
    ).count()
    completed = assignments.filter(task__status="completed").count()
    leading = Task.objects.filter(task_leader=profile, status__in=ACTIVE_TASK_STATUSES).count()

    def url(status=""):
        return f"{my_tasks_url}?status={status}" if status else my_tasks_url

    cards = [
        _card("new", _("New"), counts["assigned"], url("assigned")),
        _card("accepted", _("Accepted"), counts["accepted"], url("accepted")),
        _card("in-progress", _("In Progress"), counts["in_progress"], url("in_progress")),
        _card("overdue", _("Overdue"), counts["overdue"], url(), "danger"),
        _card("due-today", _("Due today"), counts["due_today"], url(), "warning"),
        _card("due-in-1-day", _("Due in 1 day"), counts["due_1"], url()),
        _card("due-in-2-days", _("Due in 2 days"), counts["due_2"], url()),
        _card("due-in-3-days", _("Due in 3 days"), counts["due_3"], url()),
        _card("on-review", _("On review"), on_review, url("done")),
        _card("completed", _("Completed"), completed, url()),
        _card("leading-tasks", _("Leading tasks"), leading, url()),
    ]

    deadlines = []
    upcoming = (
        open_assignments
        .filter(end_date__isnull=False)
        .select_related("task")
        .order_by("end_date")[:DEADLINE_LIST_SIZE]
    )
    for assignment in upcoming:
        days_left = (assignment.end_date - today).days
        deadlines.append({
            "task": assignment.task,
            "end_date": assignment.end_date,
            "days_left": days_left,
            "overdue_days": -days_left,
            "url": reverse("user_task_detail", args=[assignment.task_id]),
        })

    return {
        "cards": cards,
        "overdue": counts["overdue"],
        "on_time": counts["on_time"],
        "deadlines": deadlines,
    }


def _managed(scope_tasks, today):
    task_list_url = reverse("task_list")

    tasks = scope_tasks.annotate(end_date=Coalesce("extended_date", "due_date"))
    counts = tasks.aggregate(
        total=Count("id"),
        new=Count("id", filter=Q(status="new")),
        in_progress=Count("id", filter=Q(status="in_progress")),
        review=Count("id", filter=Q(status="review")),
        overdue=Count("id", filter=Q(status__in=["new", "in_progress"], end_date__lt=today)),
        completed=Count("id", filter=Q(status="completed")),
        cancelled=Count("id", filter=Q(status="cancelled")),
        no_deadline=Count("id", filter=Q(status__in=ACTIVE_TASK_STATUSES, end_date__isnull=True)),
        on_time=Count("id", filter=Q(status__in=["new", "in_progress"]) & (Q(end_date__gte=today) | Q(end_date__isnull=True))),
    )

    def url(status=""):
        return f"{task_list_url}?status={status}" if status else task_list_url

    return {
        "cards": [
            _card("all-tasks", _("All tasks"), counts["total"], url()),
            _card("new", _("New"), counts["new"], url("new")),
            _card("in-progress", _("In Progress"), counts["in_progress"], url("in_progress")),
            _card("overdue", _("Overdue"), counts["overdue"], url(), "danger"),
            _card("awaiting-review", _("Awaiting review"), counts["review"], reverse("task_review_list"), "warning"),
            _card("completed", _("Completed"), counts["completed"], url("completed")),
            _card("cancelled", _("Cancelled"), counts["cancelled"], url("cancelled")),
            _card("without-deadline", _("Without deadline"), counts["no_deadline"], url()),
        ],
        "overdue": counts["overdue"],
        "on_time": counts["on_time"],
    }


def build_home_dashboard(request, profile, scope):
    today = timezone.localdate()
    data = {"incoming": None, "managed": None, "notifications": []}

    if profile:
        data["incoming"] = _incoming(profile, today)
        data["notifications"] = list(
            Notification.objects.filter(profile=profile, is_read=False)[:DEADLINE_LIST_SIZE]
        )

    if scope["is_admin_scope"]:
        data["managed"] = _managed(scope["tasks"], today)
        data["scope_title"] = scope["scope_title"]

    summary = data["managed"] or data["incoming"] or {}
    data["overdue_total"] = summary.get("overdue", 0)
    data["on_time"] = summary.get("on_time", 0)
    return data


REMINDER_WINDOW_DAYS = 10
REMINDER_LIST_SIZE = 10


def deadline_reminders(profile):
    """Active tasks of the profile that are overdue or due within the reminder window."""
    today = timezone.localdate()
    assignments = (
        TaskAssignment.objects
        .filter(profile=profile, task__status__in=["new", "in_progress"])
        .exclude(status="done")
        .annotate(end_date=Coalesce("task__extended_date", "task__due_date"))
        .filter(end_date__lte=today + timedelta(days=REMINDER_WINDOW_DAYS))
        .select_related("task")
        .order_by("end_date")[:REMINDER_LIST_SIZE]
    )

    items = []
    for assignment in assignments:
        days_left = (assignment.end_date - today).days
        items.append({
            "task": assignment.task,
            "end_date": assignment.end_date,
            "days_left": days_left,
            "overdue_days": -days_left,
            "url": reverse("user_task_detail", args=[assignment.task_id]),
        })
    return items
