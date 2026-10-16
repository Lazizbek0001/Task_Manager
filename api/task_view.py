from django.utils.translation import gettext as _
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.utils import timezone

from taskapp.models import Task, TaskAIReview, TaskAssignment, TaskComment
from taskapp.services.groq_task_review import call_groq_task_review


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
            "attachments__uploaded_by__user",

            "comments",
            "comments__author",
            "comments__author__user",

            "ai_reviews",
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

def get_attachment_name(attachment):
    if hasattr(attachment, "name") and attachment.name:
        return attachment.name

    if attachment.file:
        return attachment.file.name.split("/")[-1]

    return _("Attachment")

def get_task_effective_end_date(task):
    extended_date = getattr(task, "extended_date", None)

    if extended_date:
        return extended_date

    return task.due_date

def get_comment_created(comment):
    if hasattr(comment, "created") and comment.created:
        return comment.created.strftime("%Y-%m-%d %H:%M")

    if hasattr(comment, "created_at") and comment.created_at:
        return comment.created_at.strftime("%Y-%m-%d %H:%M")

    return "-"

def get_attachment_created(attachment):
    if hasattr(attachment, "created") and attachment.created:
        return attachment.created.strftime("%Y-%m-%d %H:%M")

    if hasattr(attachment, "uploaded_at") and attachment.uploaded_at:
        return attachment.uploaded_at.strftime("%Y-%m-%d %H:%M")

    if hasattr(attachment, "created_at") and attachment.created_at:
        return attachment.created_at.strftime("%Y-%m-%d %H:%M")

    return "-"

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



@login_required(login_url="login")
def task_review_list_json(request):
    if not is_task_review_admin(request):
        return JsonResponse({
            "success": False,
            "message": _("Only admins can view review tasks."),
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

        latest_ai_review = (
            task.ai_reviews
            .order_by("-created_at")
            .first()
        )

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
                    "full_name": assignment.profile.full_name if assignment.profile else "-",
                    "username": assignment.profile.user.username if assignment.profile and assignment.profile.user else "-",
                    "status": assignment.status,
                    "status_display": assignment.get_status_display(),
                }
                for assignment in assignments
            ],

            "attachments": [
                {
                    "id": attachment.id,
                    "name": get_attachment_name(attachment),
                    "url": attachment.file.url if attachment.file else "#",
                    "uploaded_by": attachment.uploaded_by.full_name if attachment.uploaded_by else "-",
                    "created": get_attachment_created(attachment),
                }
                for attachment in task.attachments.all()
            ],

            "comments": [
                {
                    "id": comment.id,
                    "author": comment.author.full_name if comment.author else _("System"),
                    "body": comment.body,
                    "kind": comment.kind if hasattr(comment, "kind") else "comment",
                    "created": get_comment_created(comment),
                    "by_admin": getattr(comment, "by_admin", False),
                }
                for comment in task.comments.all().order_by("-created")[:20]
            ],

            "complete_url": reverse("task_complete", args=[task.id]),
            "reject_url": reverse("task_reject_review", args=[task.id]),
            "ai_review_url": reverse("task_ai_review_check", args=[task.id]),

            "latest_ai_review": {
                "id": latest_ai_review.id,
                "model_used": latest_ai_review.model_used,
                "recommended_action": latest_ai_review.recommended_action,
                "confidence": latest_ai_review.confidence,
                "summary": latest_ai_review.summary,
                "reasons": latest_ai_review.reasons,
                "risks": latest_ai_review.risks,
                "suggested_admin_comment": latest_ai_review.suggested_admin_comment,
                "created_at": latest_ai_review.created_at.strftime("%Y-%m-%d %H:%M"),
            } if latest_ai_review else None,
        })

    return JsonResponse({
        "success": True,
        "tasks": data,
        "pagination": review_pagination_payload(page_obj, paginator),
    })



@login_required(login_url="login")
def task_ai_review_check(request, pk):
    if request.method != "POST":
        return JsonResponse({
            "success": False,
            "message": _("Invalid AI review request."),
        }, status=400)

    if not is_task_review_admin(request):
        return JsonResponse({
            "success": False,
            "message": _("Only admins can run AI review."),
        }, status=403)

    task = get_object_or_404(
        get_task_review_queryset(request),
        pk=pk,
    )

    try:
        result = call_groq_task_review(task)

        review = TaskAIReview.objects.create(
            task=task,
            model_used=result.get("model_used", "-"),
            recommended_action=result.get("recommended_action", "needs_more_info"),
            confidence=int(result.get("confidence", 0) or 0),
            summary=result.get("summary", ""),
            reasons=result.get("reasons", []),
            risks=result.get("risks", []),
            suggested_admin_comment=result.get("suggested_admin_comment", ""),
            raw_response=result,
        )

        return JsonResponse({
            "success": True,
            "message": _("AI review completed."),
            "review": {
                "id": review.id,
                "model_used": review.model_used,
                "recommended_action": review.recommended_action,
                "confidence": review.confidence,
                "summary": review.summary,
                "reasons": review.reasons,
                "risks": review.risks,
                "suggested_admin_comment": review.suggested_admin_comment,
                "created_at": review.created_at.strftime("%Y-%m-%d %H:%M"),
            },
        })

    except Exception as error:
        review = TaskAIReview.objects.create(
            task=task,
            model_used="-",
            recommended_action="error",
            confidence=0,
            summary=str(error),
            reasons=[],
            risks=["AI review failed."],
            suggested_admin_comment="Please review manually.",
            raw_response={
                "error": str(error),
            },
        )

        return JsonResponse({
            "success": False,
            "message": str(error),
            "review": {
                "id": review.id,
                "model_used": review.model_used,
                "recommended_action": review.recommended_action,
                "confidence": review.confidence,
                "summary": review.summary,
                "reasons": review.reasons,
                "risks": review.risks,
                "suggested_admin_comment": review.suggested_admin_comment,
                "created_at": review.created_at.strftime("%Y-%m-%d %H:%M"),
            },
        }, status=500)