from django.shortcuts import render
from django.http import JsonResponse
from django.urls import reverse
from organizations.models import Branch
from profiles.models import Profile
from django.core.paginator import Paginator
from django.db.models import Q

from taskapp.models import Task

def branches_json(request):
    organization_id = request.GET.get("organization_id")

    branches = (
        Branch.objects
        .filter(is_active=True)
        .select_related("organization")
        .order_by("organization__name", "name")
    )

    if organization_id:
        branches = branches.filter(organization_id=organization_id)

    data = [
        {
            "id": branch.id,
            "name": branch.name,
            "address": branch.address or "-",
            "organization_id": branch.organization_id,
            "organization": branch.organization.name,
            "is_active": branch.is_active,
            "created": branch.created.strftime("%Y-%m-%d %H:%M"),
            "edit_url": reverse("branch_edit", args=[branch.id]),
            "delete_url": reverse("branch_delete", args=[branch.id]),
        }
        for branch in branches
    ]

    return JsonResponse({"branches": data})


def profile_list_json(request):
    search = request.GET.get("search", "").strip()
    role = request.GET.get("role", "").strip()
    organization_id = request.GET.get("organization_id")
    branch_id = request.GET.get("branch_id")

    page_number = request.GET.get("page", 1)
    per_page = request.GET.get("per_page", 10)

    try:
        per_page = int(per_page)
    except ValueError:
        per_page = 10

    if per_page not in [5, 10, 20, 50]:
        per_page = 10

    profiles = (
        Profile.objects
        .select_related("user", "organization", "branch")
        .order_by("-created")
    )

    if organization_id:
        profiles = profiles.filter(organization_id=organization_id)

    if branch_id:
        profiles = profiles.filter(branch_id=branch_id)

    if search:
        profiles = profiles.filter(
            Q(user__username__icontains=search)
            | Q(user__first_name__icontains=search)
            | Q(user__last_name__icontains=search)
            | Q(name__icontains=search)
            | Q(surname__icontains=search)
            | Q(middle_name__icontains=search)
            | Q(phone__icontains=search)
            | Q(pin__icontains=search)
        )

    if role:
        profiles = profiles.filter(role=role)

    paginator = Paginator(profiles, per_page)
    page_obj = paginator.get_page(page_number)

    data = []

    for profile in page_obj.object_list:
        data.append({
            "id": profile.id,
            "username": profile.user.username,
            "full_name": profile.full_name,
            "phone": profile.phone or "-",
            "pin": profile.pin or "-",
            "role": profile.role,
            "role_display": profile.get_role_display(),
            "organization_id": profile.organization_id,
            "branch_id": profile.branch_id,
            "organization": profile.organization.name if profile.organization else "-",
            "branch": profile.branch.name if profile.branch else "-",
            "created": profile.created.strftime("%Y-%m-%d %H:%M"),
            "photo": profile.photo.url if profile.photo else None,
        })

    return JsonResponse({
        "profiles": data,
        "pagination": {
            "current_page": page_obj.number,
            "total_pages": paginator.num_pages,
            "total_items": paginator.count,
            "has_previous": page_obj.has_previous(),
            "has_next": page_obj.has_next(),
            "previous_page": page_obj.previous_page_number() if page_obj.has_previous() else None,
            "next_page": page_obj.next_page_number() if page_obj.has_next() else None,
            "start_index": page_obj.start_index() if paginator.count else 0,
            "end_index": page_obj.end_index() if paginator.count else 0,
        }
    })


def task_list_json(request):
    organization_id = request.GET.get("organization_id")
    branch_id = request.GET.get("branch_id")
    status = request.GET.get("status", "").strip()
    priority = request.GET.get("priority", "").strip()
    search = request.GET.get("search", "").strip()

    page_number = request.GET.get("page", 1)
    per_page = request.GET.get("per_page", 10)

    try:
        per_page = int(per_page)
    except ValueError:
        per_page = 10

    if per_page not in [5, 10, 20, 50]:
        per_page = 10

    tasks = (
        Task.objects
        .select_related(
            "organization",
            "branch",
            "created_by",
            "created_by__user",
            "task_leader",
            "task_leader__user",
            "completed_by",
            "completed_by__user",
            "cancelled_by",
            "cancelled_by__user",
        )
        .prefetch_related(
            "assignments",
            "assignments__profile",
            "assignments__profile__user",
        )
        .order_by("-created")
    )

    if organization_id:
        tasks = tasks.filter(organization_id=organization_id)

    if branch_id:
        tasks = tasks.filter(branch_id=branch_id)

    if status:
        tasks = tasks.filter(status=status)

    if priority:
        tasks = tasks.filter(priority=priority)

    if search:
        tasks = tasks.filter(
            Q(title__icontains=search)
            | Q(description__icontains=search)
            | Q(task_leader__name__icontains=search)
            | Q(task_leader__surname__icontains=search)
            | Q(task_leader__middle_name__icontains=search)
            | Q(task_leader__user__username__icontains=search)
            | Q(created_by__name__icontains=search)
            | Q(created_by__surname__icontains=search)
            | Q(created_by__middle_name__icontains=search)
            | Q(created_by__user__username__icontains=search)
        ).distinct()

    paginator = Paginator(tasks, per_page)
    page_obj = paginator.get_page(page_number)

    data = []

    for task in page_obj.object_list:
        assignments = task.assignments.all()

        data.append({
            "id": task.id,
            "title": task.title,
            "description": task.description or "-",

            "organization_id": task.organization_id,
            "organization": task.organization.name if task.organization else "-",

            "branch_id": task.branch_id,
            "branch": task.branch.name if task.branch else "-",

            "status": task.status,
            "status_display": task.get_status_display(),

            "priority": task.priority,
            "priority_display": task.get_priority_display(),

            "task_leader_id": task.task_leader_id,
            "task_leader": task.task_leader.full_name if task.task_leader else "-",

            "created_by_id": task.created_by_id,
            "created_by": task.created_by.full_name if task.created_by else "-",

            "completed_by_id": task.completed_by_id,
            "completed_by": task.completed_by.full_name if task.completed_by else "-",

            "cancelled_by_id": task.cancelled_by_id,
            "cancelled_by": task.cancelled_by.full_name if task.cancelled_by else "-",

            "assignees_count": assignments.count(),
            "accepted_count": assignments.filter(
                status__in=["accepted", "in_progress", "done"]
            ).count(),
            "started_count": assignments.filter(
                status__in=["in_progress", "done"]
            ).count(),
            "done_count": assignments.filter(status="done").count(),

            "start_date": task.start_date.strftime("%Y-%m-%d") if task.start_date else "-",
            "due_date": task.due_date.strftime("%Y-%m-%d") if task.due_date else "-",
            "created": task.created.strftime("%Y-%m-%d %H:%M"),
            "updated": task.updated.strftime("%Y-%m-%d %H:%M"),

            "assign_url": reverse("task_assign", args=[task.id]),
            "cancel_url": reverse("task_cancel", args=[task.id]),
            "complete_url": reverse("task_complete", args=[task.id]),
            "delete_url": reverse("task_delete", args=[task.id]),
            "reject_url": reverse("task_reject_review", args=[task.id]),
        })

    return JsonResponse({
        "tasks": data,
        "pagination": {
            "current_page": page_obj.number,
            "total_pages": paginator.num_pages,
            "total_items": paginator.count,
            "has_previous": page_obj.has_previous(),
            "has_next": page_obj.has_next(),
            "previous_page": page_obj.previous_page_number() if page_obj.has_previous() else None,
            "next_page": page_obj.next_page_number() if page_obj.has_next() else None,
            "start_index": page_obj.start_index() if paginator.count else 0,
            "end_index": page_obj.end_index() if paginator.count else 0,
        }
    })