from datetime import datetime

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
            messages.error(request, "Task title is required.")
            return redirect("task_create")

        if not organization:
            messages.error(request, "Organization is required.")
            return redirect("task_create")

        if branch and branch.organization_id != organization.id:
            messages.error(request, "Selected branch does not belong to selected organization.")
            return redirect("task_create")

        if task_leader:
            if task_leader.organization_id != organization.id:
                messages.error(request, "Task leader must belong to selected organization.")
                return redirect("task_create")

            if branch and task_leader.branch_id != branch.id:
                messages.error(request, "Task leader must belong to selected branch.")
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

        messages.success(request, "Task created successfully.")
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
        messages.success(request, "You cannot assign users to the completed task.")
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

        messages.success(request, "Task assignments updated successfully.")
        return redirect("task_list")

    return render(request, "tasks/task_assign.html", {
        "task": task,
        "current_assignee_ids": current_assignee_ids,
    })

@login_required(login_url='login')
def task_cancel(request, pk):
    task = get_object_or_404(Task, pk=pk)
    access, sup = role_management(request)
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
        messages.error(request, "Invalid cancel request.")
        return redirect("task_list")

    if task.status == "completed":
        messages.error(request, "Completed task cannot be cancelled.")
        return redirect("task_list")

    if task.status == "cancelled":
        messages.error(request, "Task is already cancelled.")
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

    messages.success(request, "Task cancelled successfully.")
    return redirect("task_list")

@login_required(login_url='login')
def task_complete(request, pk):
    task = get_object_or_404(
        Task.objects
        .select_related("task_leader")
        .prefetch_related("assignments", "assignments__profile"),
        pk=pk,
    )
    access, sup = role_management(request)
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
        messages.error(request, "Invalid complete request.")
        return redirect("task_list")

    if not request.user.is_superuser:
        messages.error(request, "Only superuser can complete tasks.")
        return redirect("task_list")

    if task.status == "completed":
        messages.error(request, "Task is already completed.")
        return redirect("task_list")

    if task.status == "cancelled":
        messages.error(request, "Cancelled task cannot be completed.")
        return redirect("task_list")

    if task.status != "review":
        messages.error(request, "Only tasks in review can be completed.")
        return redirect("task_list")

    task.status = "completed"
    task.completed_at = timezone.now()
    task.completed_by = task.task_leader
    task.save(update_fields=["status", "completed_at", "completed_by", "updated"])

    from home.rewards import award_coins

    if task.task_leader:
        award_coins(
            profile=task.task_leader,
            amount=25,
            reason="Task completed as leader",
            task=task,
        )
        create_notification(
            profile=assignment.profile,
            title="Task is completed as a leader",
            body=f"The task {task.title} has paased the review therefore you are granted with 25 coins for completing it as a leader",
            kind="task",
        )

    started_assignments = task.assignments.filter(
        status="in_progress"
    ).select_related("profile").exclude(profile__id=task.task_leader.profile.id)

    for assignment in started_assignments:
        award_coins(
            profile=assignment.profile,
            amount=20,
            reason="Task completed as assignee",
            task=task,
        )
        create_notification(
            profile=assignment.profile,
            title="Task is completed",
            body=f"The task {task.title} has paased the review therefore you are granted with 20 coins",
            kind="task",
        )

    messages.success(request, "Task completed successfully. Coins were awarded.")
    return redirect("task_list")

@login_required(login_url='login')
def task_delete(request, pk):
    if request.method != "POST":
        return JsonResponse({
            "success": False,
            "message": "Invalid delete request.",
        }, status=400)

    task = get_object_or_404(Task, pk=pk)
    access, sup = role_management(request)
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
        "message": "Task has been deleted!",
        "task_id": pk,
    })


@login_required(login_url='login')
def task_reject_review(request, pk):
    if request.method != "POST":
        return JsonResponse({
            "success": False,
            "message": "Invalid reject request.",
        }, status=400)

    if hasattr(request.user, 'profile'):
        if request.user.profile.role == 'member':
            return JsonResponse({
                "success": False,
                "message": "Only admin can reject reviewed tasks.",
            }, status=403)

    task = get_object_or_404(Task, pk=pk)

    if task.status != "review":
        return JsonResponse({
            "success": False,
            "message": "Only tasks in review can be rejected.",
        }, status=400)

    comment_body = request.POST.get("comment", "").strip()

    if not comment_body:
        return JsonResponse({
            "success": False,
            "message": "Reject comment is required.",
        }, status=400)

    task.status = "in_progress"
    task.save(update_fields=["status", "updated"])

    admin_profile = getattr(request.user, "profile", None)
                

    comment_data = {
        "task": task,
        "body": f"Review rejected by admin:\n{comment_body}",
        'by_admin': True,
    }

    if admin_profile:
        comment_data["author"] = admin_profile

    if "kind" in [field.name for field in TaskComment._meta.fields]:
        comment_data["kind"] = "system"

    TaskComment.objects.create(**comment_data)

    for attach in TaskAssignment.objects.filter(task__id=task.id):
        create_notification(
            profile=attach.profile,
            title="Task moved to review has been rejected",
            body=f"Task {task.title} did not pass the review and has been rejected",
            kind="task",
        )
        pass

    return JsonResponse({
        "success": True,
        "message": "Review rejected. Task moved back to in progress.",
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
        messages.error(request, "Completed or cancelled tasks cannot be edited.")
        return redirect("task_list")

    request_profile = get_request_profile(request)

    organizations = Organization.objects.filter(is_active=True).order_by("name")

    if request.user.is_superuser:
        allowed_organizations = organizations
    else:
        if not request_profile:
            messages.error(request, "Your user does not have a profile.")
            return redirect("task_list")

        if request_profile.role == "organization_admin":
            allowed_organizations = organizations.filter(id=request_profile.organization_id)

        elif request_profile.role == "branch_admin":
            allowed_organizations = organizations.filter(id=request_profile.organization_id)

        else:
            messages.error(request, "You do not have permission to edit tasks.")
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
            messages.error(request, "Task title is required.")
            return redirect("task_edit", pk=task.pk)

        organization = allowed_organizations.filter(id=organization_id).first()

        if not organization:
            messages.error(request, "Valid organization is required.")
            return redirect("task_edit", pk=task.pk)

        branch = Branch.objects.filter(
            id=branch_id,
            organization=organization,
            is_active=True,
        ).first()

        if not branch:
            messages.error(request, "Valid branch is required.")
            return redirect("task_edit", pk=task.pk)

        if not request.user.is_superuser:
            if request_profile.role == "branch_admin" and branch.id != request_profile.branch_id:
                messages.error(request, "You can edit tasks only inside your branch.")
                return redirect("task_edit", pk=task.pk)

        task_leader = Profile.objects.filter(
            id=task_leader_id,
            organization=organization,
            branch=branch,
        ).first()

        if not task_leader:
            messages.error(request, "Valid task leader is required.")
            return redirect("task_edit", pk=task.pk)

        if priority not in ["low", "normal", "high", "urgent"]:
            priority = "normal"

        if start_date and due_date and start_date > due_date:
            messages.error(request, "Start date cannot be after due date.")
            return redirect("task_edit", pk=task.pk)

        if extended_date and due_date and extended_date < due_date:
            messages.error(request, "Extended date cannot be earlier than due date.")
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

        messages.success(request, "Task updated successfully.")
        return redirect("task_list")

    return render(request, "tasks/task_edit.html", {
        "task": task,
        "organizations": allowed_organizations,
    })