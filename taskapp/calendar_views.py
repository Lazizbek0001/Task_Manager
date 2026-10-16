"""Personal deadline calendar: a month grid of the signed-in user's task deadlines.

"My tasks" are the tasks the user's profile is assigned to (TaskAssignment)
plus the tasks they lead. A deadline is the extended date when set, otherwise
the due date (see taskapp.deadlines). Cancelled tasks and tasks without a
deadline never appear. Superusers and users without a profile have no
personal tasks.
"""
import calendar
from datetime import date

from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.translation import get_language

from .deadlines import ACTIVE_TASK_STATUSES, OPEN_TASK_STATUSES, annotate_end_date
from .models import Task, TaskAssignment


# Most urgent first: a day's badge takes the most urgent state among its tasks.
STATES = ("overdue", "review", "progress", "completed")
STATE_RANK = {state: rank for rank, state in enumerate(STATES)}


def _calendar_profile(user):
    if user.is_superuser:
        return None
    return getattr(user, "profile", None)


def _my_tasks(profile, only_leading=False):
    tasks = Task.objects.exclude(status="cancelled")
    if only_leading:
        tasks = tasks.filter(task_leader=profile)
    else:
        assigned = TaskAssignment.objects.filter(profile=profile).values("task_id")
        tasks = tasks.filter(Q(id__in=assigned) | Q(task_leader=profile))
    return annotate_end_date(tasks).filter(end_date__isnull=False)


def _task_state(task, today):
    if task.status == "completed":
        return "completed"
    if task.status == "review":
        return "review"
    if task.status in OPEN_TASK_STATUSES and task.end_date < today:
        return "overdue"
    return "progress"


def _full_date(day):
    # Django's "E" (alt. month) has no project translation for uz-cyrl, so the
    # Uzbek pattern is spelled with "F", which locale/src/calendar.json covers.
    language = get_language() or ""
    if language == "uz-cyrl":
        return date_format(day, "l, j-F, Y-йил")
    if language.startswith("uz"):
        return date_format(day, r"l, j-F, Y-\y\i\l")
    return f'{date_format(day, "l")}, {date_format(day, "DATE_FORMAT")}'


def _int_param(value, default, low, high):
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return number if low <= number <= high else default


def _requested_month(request, today):
    year = _int_param(request.GET.get("year"), today.year, 1, 9998)
    month = _int_param(request.GET.get("month"), today.month, 1, 12)
    return year, month


@login_required(login_url="login")
def task_calendar(request):
    today = timezone.localdate()
    year, month = _requested_month(request, today)
    return render(request, "tasks/task_calendar.html", {
        "has_profile": _calendar_profile(request.user) is not None,
        "initial_year": year,
        "initial_month": month,
        "today": today,
    })


@login_required(login_url="login")
def task_calendar_json(request):
    """Month data for the deadline calendar.

    GET params: year, month (default: current month), only_leading=1 to keep
    only tasks the user leads.

    Response::

        {
          "year": 2026, "month": 10,
          "title": "Oktabr 2026",                 # localized "Month YYYY"
          "today": "2026-10-16",
          "has_profile": true,                    # false for superusers / no profile
          "labels": {"2026-10-01": "<localized full date>", ...},   # every day of the month
          "days": {"2026-10-16": {"count": 2, "state": "overdue"}}, # only days with tasks
          "tasks": {"2026-10-16": [{"id", "title", "status", "status_display",
                                    "state", "days_left", "url"}, ...]},
          "nearest_day": {"date": "2026-10-20", "count": 1} | null
        }

    state is one of "overdue", "review", "progress", "completed"; a day's state
    is the most urgent state among its tasks. days_left is deadline - today
    (negative when overdue). nearest_day is the first day >= today with tasks,
    across all months, under the same filter.
    """
    today = timezone.localdate()
    year, month = _requested_month(request, today)
    first = date(year, month, 1)
    last = date(year, month, calendar.monthrange(year, month)[1])
    profile = _calendar_profile(request.user)

    payload = {
        "year": year,
        "month": month,
        "title": date_format(first, "F Y"),
        "today": today.isoformat(),
        "has_profile": profile is not None,
        "labels": {
            date(year, month, d).isoformat(): _full_date(date(year, month, d))
            for d in range(1, last.day + 1)
        },
        "days": {},
        "tasks": {},
        "nearest_day": None,
    }
    if profile is None:
        return JsonResponse(payload)

    only_leading = request.GET.get("only_leading") in ("1", "true", "on")
    tasks = _my_tasks(profile, only_leading)

    month_tasks = tasks.filter(end_date__gte=first, end_date__lte=last).order_by("end_date", "id")
    grouped = {}
    for task in month_tasks:
        state = _task_state(task, today)
        grouped.setdefault(task.end_date.isoformat(), []).append({
            "id": task.id,
            "title": task.title,
            "status": task.status,
            "status_display": str(task.get_status_display()),
            "state": state,
            "days_left": (task.end_date - today).days if task.status in ACTIVE_TASK_STATUSES else None,
            "url": reverse("user_task_detail", args=[task.id]),
        })
    for key, items in grouped.items():
        items.sort(key=lambda item: (STATE_RANK[item["state"]], item["id"]))
        payload["days"][key] = {"count": len(items), "state": items[0]["state"]}
    payload["tasks"] = grouped

    nearest = tasks.filter(end_date__gte=today).order_by("end_date").values_list("end_date", flat=True).first()
    if nearest:
        payload["nearest_day"] = {
            "date": nearest.isoformat(),
            "count": tasks.filter(end_date=nearest).count(),
        }
    return JsonResponse(payload)
