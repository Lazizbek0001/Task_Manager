from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.utils import timezone

from taskapp.models import Task, TaskAssignment, TaskComment


def is_task_review_admin(request):
    if request.user.is_superuser:
        return True

    profile = getattr(request.user, "profile", None)

    if not profile:
        return False

    return profile.role in ["organization_admin", "branch_admin"]


def get_task_review_queryset(request):
    tasks = (
        Task.objects
        .filter(status="review")
        .select_related(
            "organization",
            "branch",
            "created_by",
            "created_by__user",
            "task_leader",
            "task_leader__user",
        )
        .prefetch_related(
            "assignments",
            "assignments__profile",
            "assignments__profile__user",
            "attachments",
            "attachments__uploaded_by",
            "comments",
            "comments__author",
        )
        .order_by("-updated", "-created")
    )

    if request.user.is_superuser:
        return tasks

    profile = getattr(request.user, "profile", None)

    if not profile:
        return tasks.none()

    if profile.role == "organization_admin":
        return tasks.filter(organization=profile.organization)

    if profile.role == "branch_admin":
        return tasks.filter(branch=profile.branch)

    return tasks.none()


def review_date(value):
    if not value:
        return "-"

    return value.strftime("%Y-%m-%d")


def review_datetime(value):
    if not value:
        return "-"

    return value.strftime("%Y-%m-%d %H:%M")


def get_task_effective_end_date(task):
    extended_date = getattr(task, "extended_date", None)

    if extended_date:
        return extended_date

    return task.due_date


def review_pagination_payload(page_obj, paginator):
    return {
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



def task_review_list_json(request):
    if not is_task_review_admin(request):
        return JsonResponse({
            "success": False,
            "message": "Only admins can view review tasks.",
        }, status=403)

    search = request.GET.get("search", "").strip()
    page_number = request.GET.get("page", 1)
    per_page = request.GET.get("per_page", 10)

    try:
        per_page = int(per_page)
    except ValueError:
        per_page = 10

    if per_page not in [5, 10, 20, 50]:
        per_page = 10

    tasks = get_task_review_queryset(request)

    if search:
        tasks = tasks.filter(
            Q(title__icontains=search)
            | Q(description__icontains=search)
            | Q(organization__name__icontains=search)
            | Q(branch__name__icontains=search)
            | Q(task_leader__name__icontains=search)
            | Q(task_leader__surname__icontains=search)
            | Q(task_leader__middle_name__icontains=search)
            | Q(task_leader__user__username__icontains=search)
            | Q(created_by__name__icontains=search)
            | Q(created_by__surname__icontains=search)
            | Q(created_by__middle_name__icontains=search)
            | Q(created_by__user__username__icontains=search)
        )

    paginator = Paginator(tasks, per_page)
    page_obj = paginator.get_page(page_number)

    data = []

    for task in page_obj.object_list:
        assignments = task.assignments.all()
        end_date = get_task_effective_end_date(task)

        data.append({
            "id": task.id,
            "title": task.title,
            "description": task.description or "-",

            "organization": task.organization.name if task.organization else "-",
            "branch": task.branch.name if task.branch else "-",

            "task_leader": task.task_leader.full_name if task.task_leader else "-",
            "created_by": task.created_by.full_name if task.created_by else "-",

            "status": task.status,
            "status_display": task.get_status_display(),

            "priority": task.priority,
            "priority_display": task.get_priority_display(),

            "assignees_count": assignments.count(),
            "accepted_count": assignments.filter(status__in=["accepted", "in_progress", "done"]).count(),
            "started_count": assignments.filter(status__in=["in_progress", "done"]).count(),
            "done_count": assignments.filter(status="done").count(),

            "start_date": review_date(task.start_date),
            "due_date": review_date(task.due_date),
            "extended_date": review_date(getattr(task, "extended_date", None)),
            "end_date": review_date(end_date),

            "created": review_datetime(task.created),
            "updated": review_datetime(task.updated),

            "assignments": [
                {
                    "id": assignment.id,
                    "profile_id": assignment.profile_id,
                    "full_name": assignment.profile.full_name,
                    "username": assignment.profile.user.username,
                    "status": assignment.status,
                    "status_display": assignment.get_status_display(),
                }
                for assignment in assignments
            ],

            # existing URLs
            "complete_url": reverse("task_complete", args=[task.id]),
            "reject_url": reverse("task_reject_review", args=[task.id]),
            "attachments": [
                {
                    "id": attachment.id,
                    "name": attachment.name if hasattr(attachment, "name") else attachment.file.name.split("/")[-1],
                    "url": attachment.file.url,
                    "uploaded_by": attachment.uploaded_by.full_name if attachment.uploaded_by else "-",
                    "created": attachment.created.strftime("%Y-%m-%d %H:%M") if hasattr(attachment, "created") and attachment.created else "-",
                }
                for attachment in task.attachments.all()
            ],

            "comments": [
                {
                    "id": comment.id,
                    "author": comment.author.full_name if comment.author else "System",
                    "body": comment.body,
                    "kind": comment.kind if hasattr(comment, "kind") else "comment",
                    "created": comment.created.strftime("%Y-%m-%d %H:%M") if hasattr(comment, "created") and comment.created else "-",
                    "by_admin": getattr(comment, "by_admin", False),
                }
                for comment in task.comments.all().order_by("-created")[:20]
            ],
        })

    return JsonResponse({
        "success": True,
        "tasks": data,
        "pagination": review_pagination_payload(page_obj, paginator),
    })