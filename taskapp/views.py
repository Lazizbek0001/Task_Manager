from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.utils import timezone

from organizations.models import Organization, Branch
from profiles.models import Profile
from taskapp.models import Task, TaskAssignment
# Create your views here.

@login_required
def task_list(request):
    organizations = Organization.objects.filter(is_active=True).order_by("name")

    return render(request, "tasks/task_list.html", {
        "organizations": organizations,
    })


@login_required
def task_create(request):
    organizations = Organization.objects.filter(is_active=True).order_by("name")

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

        messages.success(request, "Task created successfully.")
        return redirect("task_list")

    return render(request, "tasks/task_form.html", {
        "organizations": organizations,
    })


@login_required
def task_assign(request, pk):
    task = get_object_or_404(
        Task.objects.select_related(
            "organization",
            "branch",
            "task_leader",
        ),
        pk=pk,
    )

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

        messages.success(request, "Task assignments updated successfully.")
        return redirect("task_list")

    return render(request, "tasks/task_assign.html", {
        "task": task,
        "current_assignee_ids": current_assignee_ids,
    })

@login_required
def task_cancel(request, pk):
    task = get_object_or_404(Task, pk=pk)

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

    messages.success(request, "Task cancelled successfully.")
    return redirect("task_list")

@login_required
def task_complete(request, pk):
    task = get_object_or_404(Task, pk=pk)

    if request.method != "POST":
        messages.error(request, "Invalid complete request.")
        return redirect("task_list")

    if task.status == "completed":
        messages.error(request, "Task is already completed.")
        return redirect("task_list")

    if task.status == "cancelled":
        messages.error(request, "Cancelled task cannot be completed.")
        return redirect("task_list")

    if request.user.is_superuser:
        task.status = "completed"
        task.completed_at = timezone.now()
        task.completed_by = task.task_leader
        task.save(update_fields=["status", "completed_at", "completed_by", "updated"])

        messages.success(request, "Task completed successfully.")
        return redirect("task_list")

    profile = getattr(request.user, "profile", None)

    if not profile:
        messages.error(request, "Your user does not have a profile.")
        return redirect("task_list")

    if task.task_leader_id != profile.id:
        messages.error(request, "Only task leader can complete this task.")
        return redirect("task_list")

    task.finish(profile)

    messages.success(request, "Task completed successfully.")
    return redirect("task_list")