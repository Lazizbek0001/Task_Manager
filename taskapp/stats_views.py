"""Employee statistics report for admins (superuser, organization and branch admins).

One row per employee profile in the admin's scope, with counts of that
profile's task assignments (period = TaskAssignment.assigned_at date).
"""
import csv
from datetime import date, timedelta

from django.contrib.auth.decorators import login_required
from django.db.models import Count, Exists, OuterRef, Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.utils.translation import gettext as _

from taskapp.deadlines import (
    OPEN_TASK_STATUSES,
    annotate_completed_day,
    annotate_end_date,
    due_q,
    late_q,
)
from taskapp.models import TaskComment


ADMIN_ROLES = ("organization_admin", "branch_admin")
PER_PAGE = 20
PERIODS = ("this_month", "last_month", "this_year", "all", "custom")
REJECTION_PREFIX = "Review rejected by admin"

# Count keys in display order.
COUNT_KEYS = (
    "total",
    "in_progress",
    "overdue",
    "completed",
    "late",
    "review",
    "rejected",
    "not_accepted",
)
SORT_KEYS = ("name",) + COUNT_KEYS


def _has_access(request):
    if request.user.is_superuser:
        return True
    profile = getattr(request.user, "profile", None)
    return bool(profile and profile.role in ADMIN_ROLES)


def _denied_message():
    return _("You don't have access to this report.")


def _parse_date(value):
    try:
        return date.fromisoformat((value or "").strip())
    except ValueError:
        return None


def _period_range(params, today=None):
    """Return (period_key, date_from, date_to); dates are inclusive or None."""
    today = today or timezone.localdate()
    period = params.get("period") or ""
    date_from = _parse_date(params.get("date_from"))
    date_to = _parse_date(params.get("date_to"))

    if period not in PERIODS:
        period = "custom" if (date_from or date_to) else "this_month"

    if period == "this_month":
        start = today.replace(day=1)
        end = (start + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        return period, start, end
    if period == "last_month":
        end = today.replace(day=1) - timedelta(days=1)
        return period, end.replace(day=1), end
    if period == "this_year":
        return period, today.replace(month=1, day=1), today.replace(month=12, day=31)
    if period == "all":
        return period, None, None

    if date_from and date_to and date_from > date_to:
        date_from, date_to = date_to, date_from
    return "custom", date_from, date_to


def _count_expressions(today):
    open_task = Q(task__status__in=OPEN_TASK_STATUSES) & ~Q(status="done")
    return {
        "total": Count("id"),
        "in_progress": Count("id", filter=open_task),
        "overdue": Count("id", filter=open_task & due_q("overdue", today)),
        "completed": Count("id", filter=Q(task__status="completed")),
        "late": Count("id", filter=late_q("task__")),
        "review": Count(
            "id",
            filter=(Q(status="done") | Q(task__status="review"))
            & ~Q(task__status__in=["completed", "cancelled"]),
        ),
        # One assignment per (task, profile), so counting assignments counts distinct tasks.
        "rejected": Count("id", filter=Q(was_rejected=True)),
        "not_accepted": Count("id", filter=Q(status="assigned", task__status__in=OPEN_TASK_STATUSES)),
    }


def build_report(request, params):
    """Compute the full (unpaginated) report for the request's scope."""
    from api.views import get_dashboard_scope  # local import: api.views imports home.views

    scope = get_dashboard_scope(request)
    today = timezone.localdate()
    period, date_from, date_to = _period_range(params, today)

    profiles = scope["profiles"]
    search = (params.get("search") or "").strip()
    # Every word must match the username or a part of the name ("ali valiyev" works).
    for word in search.split():
        profiles = profiles.filter(
            Q(user__username__icontains=word)
            | Q(name__icontains=word)
            | Q(surname__icontains=word)
            | Q(middle_name__icontains=word)
        )

    assignments = scope["assignments"].filter(profile__in=profiles.values("id"))
    if date_from:
        assignments = assignments.filter(assigned_at__date__gte=date_from)
    if date_to:
        assignments = assignments.filter(assigned_at__date__lte=date_to)

    assignments = annotate_completed_day(annotate_end_date(assignments, "task__"), "task__")
    assignments = assignments.annotate(
        was_rejected=Exists(
            TaskComment.objects.filter(
                task=OuterRef("task_id"),
                by_admin=True,
                body__startswith=REJECTION_PREFIX,
            )
        )
    )
    grouped = (
        assignments.order_by()
        .values("profile_id")
        .annotate(**_count_expressions(today))
    )
    counts = {row["profile_id"]: row for row in grouped}

    rows = []
    for profile in profiles:
        stats = counts.get(profile.id, {})
        row = {
            "id": profile.id,
            "name": profile.full_name,
            "username": profile.user.username,
            "role": profile.role,
            "role_display": str(profile.get_role_display()),
            "branch": profile.branch.name if profile.branch else "",
        }
        for key in COUNT_KEYS:
            row[key] = stats.get(key, 0)
        rows.append(row)

    sort = params.get("sort") if params.get("sort") in SORT_KEYS else "total"
    direction = params.get("dir") if params.get("dir") in ("asc", "desc") else ("asc" if sort == "name" else "desc")
    reverse = direction == "desc"
    name_key = lambda r: (r["name"] or "").casefold()  # noqa: E731
    rows.sort(key=name_key)  # stable tie-breaker
    if sort != "name":
        rows.sort(key=lambda r: r[sort], reverse=reverse)
    elif reverse:
        rows.reverse()

    totals = {key: sum(r[key] for r in rows) for key in COUNT_KEYS}

    return {
        "scope_title": str(scope.get("scope_title") or ""),
        "period": {
            "key": period,
            "date_from": date_from.isoformat() if date_from else None,
            "date_to": date_to.isoformat() if date_to else None,
        },
        "search": search,
        "sort": sort,
        "dir": direction,
        "rows": rows,
        "totals": totals,
    }


@login_required(login_url="login")
def employee_stats(request):
    if not _has_access(request):
        return render(
            request,
            "stats/employee_stats.html",
            {"denied": True, "denied_message": _denied_message()},
            status=403,
        )
    return render(request, "stats/employee_stats.html", {"denied": False})


@login_required(login_url="login")
def employee_stats_json(request):
    if not _has_access(request):
        return JsonResponse({"success": False, "message": _denied_message()}, status=403)

    report = build_report(request, request.GET)
    rows = report.pop("rows")
    total_items = len(rows)
    total_pages = max(1, -(-total_items // PER_PAGE))
    try:
        page = int(request.GET.get("page") or 1)
    except ValueError:
        page = 1
    page = min(max(page, 1), total_pages)
    offset = (page - 1) * PER_PAGE
    page_rows = rows[offset:offset + PER_PAGE]

    return JsonResponse({
        "success": True,
        **report,
        "rows": page_rows,
        "pagination": {
            "page": page,
            "per_page": PER_PAGE,
            "total_items": total_items,
            "total_pages": total_pages,
            "start": offset + 1 if page_rows else 0,
            "end": offset + len(page_rows),
            "has_prev": page > 1,
            "has_next": page < total_pages,
        },
    })


@login_required(login_url="login")
def employee_stats_export(request):
    if not _has_access(request):
        return JsonResponse({"success": False, "message": _denied_message()}, status=403)

    report = build_report(request, request.GET)
    filename = f"employee-stats-{timezone.localdate().isoformat()}.csv"
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response.write("﻿")

    writer = csv.writer(response)
    writer.writerow([
        _("Employee"),
        _("Username"),
        _("Role"),
        _("Branch"),
        _("Total"),
        _("In Progress"),
        _("Overdue"),
        _("Completed"),
        _("Completed late"),
        _("On review"),
        _("Rejected"),
        _("Not accepted"),
    ])
    for row in report["rows"]:
        writer.writerow(
            [row["name"], row["username"], row["role_display"], row["branch"]]
            + [row[key] for key in COUNT_KEYS]
        )
    writer.writerow([_("Total"), "", "", ""] + [report["totals"][key] for key in COUNT_KEYS])
    return response
