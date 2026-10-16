from datetime import datetime
from django.utils.translation import gettext as _
from django.db import transaction

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.utils import timezone

from home.helpers import role_management
from home.views import get_request_profile
from notifications.services import create_notification
from organizations.models import Organization, Branch
from profiles.models import Profile
from taskapp.models import Task, TaskAssignment, TaskComment
from taskapp.services.review import TaskReviewError, complete_task, reject_task_review
# Create your views here.

@login_required(login_url='login')
def task_list(request):
    organizations = Organization.objects.filter(is_active=True).order_by("name")

    return render(request, "tasks/task_list.html", {
        "organizations": organizations,
    })


@login_required(login_url='login')
def task_create(request):
    organizations = Organization.objects.filter(is_active=True).order_by("name")
    access, sup = role_management(request)
    if not sup:
        if not access['org']:
            return redirect('home')
        else:
            organizations = organizations.filter(id=access['org'])

    if request.method == "POST":
        title = request.POST.get("title", "").strip()
        description = request.POST.get("description", "").strip()

        organization_id = request.POST.get("organization")
        branch_id = request.POST.get("branch") or None

        task_leader_id = request.POST.get("task_leader") or None
        priority = request.POST.get("priority", "normal")

        start_date = request.POST.get("start_date") or None
        due_date = request.POST.get("due_date") or None

        assignee_ids = request.POST.getlist("assignees")

        organization = Organization.objects.filter(id=organization_id).first()
        branch = Branch.objects.filter(id=branch_id).first() if branch_id else None
        task_leader = Profile.objects.filter(id=task_leader_id).first() if task_leader_id else None

        if not title:
            messages.error(request, _("Task title is required."))
            return redirect("task_create")

        if not organization:
            messages.error(request, _("Organization is required."))
            return redirect("task_create")

        if branch and branch.organization_id != organization.id:
            messages.error(request, _("Selected branch does not belong to selected organization."))
            return redirect("task_create")

        if task_leader:
            if task_leader.organization_id != organization.id:
                messages.error(request, _("Task leader must belong to selected organization."))
                return redirect("task_create")

            if branch and task_leader.branch_id != branch.id:
                messages.error(request, _("Task leader must belong to selected branch."))
                return redirect("task_create")

        created_by = None

        if not request.user.is_superuser:
            created_by = getattr(request.user, "profile", None)

        task = Task.objects.create(
            organization=organization,
            branch=branch,
            title=title,
            description=description,
            created_by=created_by,
            task_leader=task_leader,
            priority=priority,
            start_date=start_date,
            due_date=due_date,
        )
        create_notification(
            profile=task_leader,
            title="Task is assigned to as a leader",
            body=f"The task {task.title} has been assigned to you as a leader deadline is {task.due_date}",
            kind="task",
        )

        allowed_profiles = Profile.objects.filter(organization=organization)

        if branch:
            allowed_profiles = allowed_profiles.filter(branch=branch)

        assigned_by = created_by

        for profile in allowed_profiles.filter(id__in=assignee_ids):
            TaskAssignment.objects.get_or_create(
                task=task,
                profile=profile,
                defaults={
                    "assigned_by": assigned_by,
                }
            )
            create_notification(
                profile=profile,
                title="Task is assigned",
                body=f"The task {task.title} has been assigned to you deadline is {task.due_date}",
                kind="task",
            )

        messages.success(request, _("Task created successfully."))
        return redirect("task_list")

    return render(request, "tasks/task_form.html", {
        "organizations": organizations,
    })


@login_required(login_url='login')
def task_assign(request, pk):
    
    task = get_object_or_404(
        Task.objects.select_related(
            "organization",
            "branch",
            "task_leader",
        ),
        pk=pk,
    )
    access, sup = role_management(request)
    if not sup:
        if not access['org']:
            return redirect('home')
        else:
            if access['branch']:
                if task.branch.id != access['branch']:
                    return redirect('home')
            elif access['org']:
                if task.organization.id != access['org']:
                    return redirect('home')


    if task.status == 'completed':
        messages.success(request, _("You cannot assign users to the completed task."))
        return redirect("home")

    current_assignee_ids = list(
        task.assignments.values_list("profile_id", flat=True)
    )

    if request.method == "POST":
        assignee_ids = request.POST.getlist("assignees")

        allowed_profiles = Profile.objects.filter(organization=task.organization)

        if task.branch_id:
            allowed_profiles = allowed_profiles.filter(branch=task.branch)

        existing_assignments = TaskAssignment.objects.filter(task=task)
        existing_assignments.exclude(profile_id__in=assignee_ids).delete()

        assigned_by = None

        if not request.user.is_superuser:
            assigned_by = getattr(request.user, "profile", None)

        for profile in allowed_profiles.filter(id__in=assignee_ids):
            TaskAssignment.objects.get_or_create(
                task=task,
                profile=profile,
                defaults={
                    "assigned_by": assigned_by,
                }
            )
            create_notification(
                profile=profile,
                title="Task is assigned",
                body=f"The task {task.title} has been assigned to you deadline is {task.due_date}",
                kind="task",
            )

        messages.success(request, _("Task assignments updated successfully."))
        return redirect("task_list")

    return render(request, "tasks/task_assign.html", {
        "task": task,
        "current_assignee_ids": current_assignee_ids,
    })

@login_required(login_url='login')
def task_cancel(request, pk):
    task = get_object_or_404(Task, pk=pk)
    access, sup = role_management(request)
    if not sup:
        if not access['org']:
            return redirect('home')
        else:
            if access['branch']:
                if task.branch.id != access['branch']:
                    return redirect('home')
            elif access['org']:
                if task.organization.id != access['org']:
                    return redirect('home')

    if request.method != "POST":
        messages.error(request, _("Invalid cancel request."))
        return redirect("task_list")

    if task.status == "completed":
        messages.error(request, _("Completed task cannot be cancelled."))
        return redirect("task_list")

    if task.status == "cancelled":
        messages.error(request, _("Task is already cancelled."))
        return redirect("task_list")

    cancelled_by = None

    if not request.user.is_superuser:
        cancelled_by = getattr(request.user, "profile", None)

    task.cancel(cancelled_by)
    for attach in TaskAssignment.objects.filter(task__id=pk):
        create_notification(
            profile=attach.profile,
            title="Task is assigned",
            body=f"The task {task.title} has been canceled",
            kind="task",
        )

    messages.success(request, _("Task cancelled successfully."))
    return redirect("task_list")

@login_required(login_url="login")
def task_complete(request, pk):
    if request.method != "POST":
        return JsonResponse({
            "success": False,
            "message": _("Invalid complete request."),
        }, status=400)

    task = get_object_or_404(
        Task.objects
        .select_related(
            "organization",
            "branch",
            "task_leader",
            "task_leader__user",
        )
        .prefetch_related(
            "assignments",
            "assignments__profile",
            "assignments__profile__user",
        ),
        pk=pk,
    )

    access, sup = role_management(request)

    if not access and not sup:
        return JsonResponse({
            "success": False,
            "message": _("You do not have permission to complete this task."),
        }, status=403)

    if not sup:
        if isinstance(access, dict):
            if access.get("branch"):
                if task.branch_id != access["branch"]:
                    return JsonResponse({
                        "success": False,
                        "message": _("You cannot complete tasks from another branch."),
                    }, status=403)

            elif access.get("org"):
                if task.organization_id != access["org"]:
                    return JsonResponse({
                        "success": False,
                        "message": _("You cannot complete tasks from another organization."),
                    }, status=403)

    if task.status == "completed":
        return JsonResponse({
            "success": False,
            "message": _("Task is already completed."),
        }, status=400)

    if task.status == "cancelled":
        return JsonResponse({
            "success": False,
            "message": _("Cancelled task cannot be completed."),
        }, status=400)

    if task.status != "review":
        return JsonResponse({
            "success": False,
            "message": _("Only tasks in review can be completed."),
        }, status=400)

    try:
        awarded = complete_task(task, actor=get_request_profile(request))
    except TaskReviewError as error:
        return JsonResponse({"success": False, "message": error.message}, status=error.status)

    return JsonResponse({
        "success": True,
        "message": _("Task approved and completed. Coins were awarded."),
        "task_id": task.id,
        "new_status": task.status,
        "new_status_display": task.get_status_display(),
        "awarded": awarded,
    })


@login_required(login_url='login')
def task_delete(request, pk):
    if request.method != "POST":
        return JsonResponse({
            "success": False,
            "message": _("Invalid delete request."),
        }, status=400)

    task = get_object_or_404(Task, pk=pk)
    access, sup = role_management(request)
    if not sup:
        if not access['org']:
            return redirect('home')
        else:
            if access['branch']:
                if task.branch.id != access['branch']:
                    return redirect('home')
            elif access['org']:
                if task.organization.id != access['org']:
                    return redirect('home')
    task.delete()

    return JsonResponse({
        "success": True,
        "message": _("Task has been deleted!"),
        "task_id": pk,
    })


@login_required(login_url="login")
def task_reject_review(request, pk):
    if request.method != "POST":
        return JsonResponse({
            "success": False,
            "message": _("Invalid reject request."),
        }, status=400)

    user_profile = getattr(request.user, "profile", None)

    if not request.user.is_superuser:
        if not user_profile:
            return JsonResponse({
                "success": False,
                "message": _("Your user does not have a profile."),
            }, status=403)

        if user_profile.role not in ["organization_admin", "branch_admin"]:
            return JsonResponse({
                "success": False,
                "message": _("Only admin can reject reviewed tasks."),
            }, status=403)

    task = get_object_or_404(Task, pk=pk)

    try:
        reject_task_review(task, actor=user_profile, comment=request.POST.get("comment", ""))
    except TaskReviewError as error:
        return JsonResponse({"success": False, "message": error.message}, status=error.status)

    return JsonResponse({
        "success": True,
        "message": _("Review rejected. Task moved back to in progress."),
        "task_id": task.id,
        "new_status": task.status,
        "new_status_display": task.get_status_display(),
    })


def parse_date_or_none(value):
    if not value:
        return None

    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


@login_required(login_url='login')
def task_edit(request, pk):
    task = get_object_or_404(
        Task.objects.select_related(
            "organization",
            "branch",
            "task_leader",
            "created_by",
        ),
        pk=pk,
    )

    if task.status in ["completed", "cancelled"]:
        messages.error(request, _("Completed or cancelled tasks cannot be edited."))
        return redirect("task_list")

    request_profile = get_request_profile(request)

    organizations = Organization.objects.filter(is_active=True).order_by("name")

    if request.user.is_superuser:
        allowed_organizations = organizations
    else:
        if not request_profile:
            messages.error(request, _("Your user does not have a profile."))
            return redirect("task_list")

        if request_profile.role == "organization_admin":
            allowed_organizations = organizations.filter(id=request_profile.organization_id)

        elif request_profile.role == "branch_admin":
            allowed_organizations = organizations.filter(id=request_profile.organization_id)

        else:
            messages.error(request, _("You do not have permission to edit tasks."))
            return redirect("home")

    if request.method == "POST":
        title = request.POST.get("title", "").strip()
        description = request.POST.get("description", "").strip()

        organization_id = request.POST.get("organization") or None
        branch_id = request.POST.get("branch") or None
        task_leader_id = request.POST.get("task_leader") or None

        priority = request.POST.get("priority", "normal").strip()

        start_date = parse_date_or_none(request.POST.get("start_date"))
        due_date = parse_date_or_none(request.POST.get("due_date"))
        extended_date = parse_date_or_none(request.POST.get("extended_date"))

        if not title:
            messages.error(request, _("Task title is required."))
            return redirect("task_edit", pk=task.pk)

        organization = allowed_organizations.filter(id=organization_id).first()

        if not organization:
            messages.error(request, _("Valid organization is required."))
            return redirect("task_edit", pk=task.pk)

        branch = Branch.objects.filter(
            id=branch_id,
            organization=organization,
            is_active=True,
        ).first()

        if not branch:
            messages.error(request, _("Valid branch is required."))
            return redirect("task_edit", pk=task.pk)

        if not request.user.is_superuser:
            if request_profile.role == "branch_admin" and branch.id != request_profile.branch_id:
                messages.error(request, _("You can edit tasks only inside your branch."))
                return redirect("task_edit", pk=task.pk)

        task_leader = Profile.objects.filter(
            id=task_leader_id,
            organization=organization,
            branch=branch,
        ).first()

        if not task_leader:
            messages.error(request, _("Valid task leader is required."))
            return redirect("task_edit", pk=task.pk)

        if priority not in ["low", "normal", "high", "urgent"]:
            priority = "normal"

        if start_date and due_date and start_date > due_date:
            messages.error(request, _("Start date cannot be after due date."))
            return redirect("task_edit", pk=task.pk)

        if extended_date and due_date and extended_date < due_date:
            messages.error(request, _("Extended date cannot be earlier than due date."))
            return redirect("task_edit", pk=task.pk)

        task.title = title
        task.description = description
        task.organization = organization
        task.branch = branch
        task.task_leader = task_leader
        task.priority = priority
        task.start_date = start_date
        task.due_date = due_date
        task.extended_date = extended_date

        task.save(update_fields=[
            "title",
            "description",
            "organization",
            "branch",
            "task_leader",
            "priority",
            "start_date",
            "due_date",
            "extended_date",
            "updated",
        ])

        messages.success(request, _("Task updated successfully."))
        return redirect("task_list")

    return render(request, "tasks/task_edit.html", {
        "task": task,
        "organizations": allowed_organizations,
    })

def is_task_review_admin(request):
    if request.user.is_superuser:
        return True

    profile = getattr(request.user, "profile", None)

    if not profile:
        return False

    return profile.role in ["organization_admin", "branch_admin"]



@login_required(login_url="login")
def task_review_list(request):
    if not is_task_review_admin(request):
        return redirect("dashboard")

    return render(request, "tasks/task_review_list.html")
