# profiles/views.py
from django.shortcuts import get_object_or_404, render, redirect
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import JsonResponse
from home.helpers import role_management
from notifications.services import create_notification
from profiles.models import Profile
from organizations.models import Organization, Branch
from django.contrib import messages
from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import User
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from taskapp.models import Task, TaskAssignment, TaskAttachment, TaskComment
from django.utils import timezone
from django.db import transaction
from oneface import client as oneface
from oneface.links import link_user
from oneface.models import provisioned_link

@login_required(login_url='login')
def profile_add(request):
    access, sup = role_management(request)
    organizations = Organization.objects.filter(is_active=True).order_by("name")
    if sup:
        pass
    elif access['org']:
        if access["branch"]:
            organizations = organizations.filter(id=access["org"])
        else:
            organizations = organizations.filter(id=access['org'])
    else:
        return redirect('home')
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        name = request.POST.get("name", "").strip()
        surname = request.POST.get("surname", "").strip()
        middle_name = request.POST.get("middle_name", "").strip()
        phone = request.POST.get("phone", "").strip()
        birth_date = request.POST.get("birth_date") or None
        pin = request.POST.get("pin") or None
        role = request.POST.get("role", "member")
        organization_id = request.POST.get("organization") or None
        branch_id = request.POST.get("branch") or None
        photo = request.FILES.get("photo")

        if not username:
            messages.error(request, "Username is required.")
            return redirect("profile_add")

        if not password:
            messages.error(request, "Password is required.")
            return redirect("profile_add")

        if User.objects.filter(username=username).exists():
            messages.error(request, "This username already exists.")
            return redirect("profile_add")

        if pin and Profile.objects.filter(pin=pin).exists():
            messages.error(request, "This PIN already exists.")
            return redirect("profile_add")

        organization = None
        branch = None

        if organization_id:
            organization = Organization.objects.filter(id=organization_id).first()

        if branch_id:
            branch = Branch.objects.filter(id=branch_id).first()

        if branch and organization and branch.organization_id != organization.id:
            messages.error(request, "Selected branch does not belong to selected organization.")
            return redirect("profile_add")

        try:
            sub = oneface.create_user(
                username=username,
                password=password,
                first_name=name,
                last_name=surname,
            )
        except oneface.OneFaceError as e:
            messages.error(request, str(e))
            return redirect("profile_add")

        with transaction.atomic():
            user = User.objects.create(
                username=username,
                password=make_password(password),  # same password works here and on one-face
                first_name=name,
                last_name=surname,
            )
            link_user(user, sub, provisioned=True)

        Profile.objects.create(
            user=user,
            organization=organization,
            branch=branch,
            photo=photo,
            name=name,
            surname=surname,
            middle_name=middle_name,
            phone=phone,
            birth_date=birth_date,
            pin=pin,
            role=role,
        )

        messages.success(request, "Profile created successfully.")
        return redirect("profile_list")

    context = {
        "organizations": organizations,
        "role_choices": Profile._meta.get_field("role").choices,
    }

    return render(request, "profiles/profile_add.html", context)

@login_required(login_url='login')
def profile_list(request):
    access, sup = role_management(request)
    if not access:
        return redirect('home')
    organizations = Organization.objects.all()
    if not sup:
        if access['org']:
            organizations = organizations.filter(id=access['org'])
    return render(request, "profiles/profile_list.html", {'organizations':organizations})

def get_request_profile(request):
    if request.user.is_superuser:
        return None

    try:
        return request.user.profile
    except Profile.DoesNotExist:
        return None


def can_user_interact_with_task(task, profile):
    assignment = TaskAssignment.objects.filter(
        task=task,
        profile=profile,
    ).first()

    if not assignment:
        return False, "You are not assigned to this task."

    if assignment.status not in ["accepted", "in_progress"]:
        return False, "Accept or start this task before adding comments or attachments."

    if task.status in ["review", "completed", "cancelled"]:
        return False, "Comments and attachments are locked because this task is already in review, completed, or cancelled."

    return True, ""


@login_required(login_url='login')
def users_data(request):
    profile = get_request_profile(request)

    assigned_tasks_count = 0
    leading_tasks_count = 0
    active_assignments_count = 0

    if profile:
        assigned_tasks_count = TaskAssignment.objects.filter(profile=profile).count()
        leading_tasks_count = Task.objects.filter(task_leader=profile).count()
        active_assignments_count = TaskAssignment.objects.filter(
            profile=profile,
            status__in=["accepted", "in_progress"],
        ).count()

    return render(request, "users/users_data.html", {
        "profile": profile,
        "assigned_tasks_count": assigned_tasks_count,
        "leading_tasks_count": leading_tasks_count,
        "completed_assignments_count": active_assignments_count,
    })


@login_required(login_url='login')
def user_password_change(request):
    if request.method == "POST":
        form = PasswordChangeForm(request.user, request.POST)

        if form.is_valid():
            link = provisioned_link(request.user)
            if link:
                try:
                    oneface.update_user(link.sub, password=form.cleaned_data["new_password1"])
                except oneface.OneFaceError as e:
                    messages.error(request, f"Password not changed: {e}")
                    return redirect("user_password_change")
            user = form.save()
            update_session_auth_hash(request, user)

            messages.success(request, "Password changed successfully.")
            return redirect("users_data")

        messages.error(request, "Please correct the password errors below.")
    else:
        form = PasswordChangeForm(request.user)
        if hasattr(request.user, "profile"):
            create_notification(
                profile=request.user.profile,
                title="Password changed",
                body=f"Password is changed",
                kind="password",
            )

    return render(request, "users/password_change.html", {
        "form": form,
    })


@login_required(login_url="login")
def user_tasks(request):
    profile = get_request_profile(request)

    if not profile:
        messages.error(request, "Your user does not have a profile.")
        return redirect("dashboard")

    return render(request, "users/user_tasks.html", {
        "profile": profile,
    })

@login_required(login_url='login')
def user_task_detail(request, task_id):
    profile = get_request_profile(request)

    if not profile:
        messages.error(request, "Your user does not have a profile.")
        return redirect("user_tasks")

    task = get_object_or_404(
        Task.objects
        .select_related(
            "organization",
            "branch",
            "created_by",
            "task_leader",
            "completed_by",
            "cancelled_by",
        )
        .prefetch_related(
            "assignments",
            "assignments__profile",
            "assignments__profile__user",
            "comments",
            "comments__author",
            "attachments",
            "attachments__uploaded_by",
        ),
        id=task_id,
    )

    assignment = (
        TaskAssignment.objects
        .filter(task=task, profile=profile)
        .first()
    )

    is_assigned = assignment is not None
    is_leader = task.task_leader_id == profile.id

    if not is_assigned and not is_leader:
        messages.error(request, "You do not have access to this task.")
        return redirect("user_tasks")

    can_interact = False
    interaction_lock_reason = ""

    if not assignment:
        interaction_lock_reason = "You are not assigned to this task."
    elif assignment.status not in ["accepted", "in_progress"]:
        interaction_lock_reason = "Accept or start this task before adding comments or attachments."
    elif task.status in ["review", "completed", "cancelled"]:
        interaction_lock_reason = "Comments and attachments are locked because this task is already in review, completed, or cancelled."
    else:
        can_interact = True

    assignments = (
        task.assignments
        .select_related("profile", "profile__user")
        .order_by("profile__surname", "profile__name", "profile__user__username")
    )

    comments = (
        task.comments
        .select_related("author", "author__user")
        .order_by("-created")
    )

    attachments = (
        task.attachments
        .select_related("uploaded_by", "uploaded_by__user")
        .order_by("-uploaded_at")
    )

    return render(request, "users/user_task_detail.html", {
        "profile": profile,
        "task": task,
        "assignment": assignment,
        "assignments": assignments,
        "comments": comments,
        "attachments": attachments,
        "is_assigned": is_assigned,
        "is_leader": is_leader,
        "can_interact": can_interact,
        "interaction_lock_reason": interaction_lock_reason,
    })
@login_required(login_url='login')
def user_task_accept(request, task_id):
    if request.method != "POST":
        messages.error(request, "Invalid request.")
        return redirect("user_task_detail", task_id=task_id)

    profile = get_request_profile(request)

    if not profile:
        messages.error(request, "Your user does not have a profile.")
        return redirect("user_tasks")

    assignment = get_object_or_404(
        TaskAssignment,
        task_id=task_id,
        profile=profile,
    )

    if assignment.task.status in ["review", "completed", "cancelled"]:
        messages.error(request, "You cannot accept this task because it is already locked.")
        return redirect("user_task_detail", task_id=task_id)

    try:
        assignment.accept()
        messages.success(request, "Task accepted successfully.")
    except Exception as error:
        messages.error(request, str(error))

    return redirect("user_task_detail", task_id=task_id)
@login_required(login_url='login')
def user_task_start(request, task_id):
    if request.method != "POST":
        messages.error(request, "Invalid request.")
        return redirect("user_task_detail", task_id=task_id)

    profile = get_request_profile(request)

    if not profile:
        messages.error(request, "Your user does not have a profile.")
        return redirect("user_tasks")

    assignment = get_object_or_404(
        TaskAssignment,
        task_id=task_id,
        profile=profile,
    )

    if assignment.task.status in ["review", "completed", "cancelled"]:
        messages.error(request, "You cannot start this task because it is already locked.")
        return redirect("user_task_detail", task_id=task_id)

    try:
        assignment.start()
        messages.success(request, "Task started successfully.")
    except Exception as error:
        messages.error(request, str(error))

    from home.rewards import award_coins

    if profile:
        award_coins(
            profile=profile,
            amount=10,
            reason="For staring the task",
            task=assignment.task,
        )
    create_notification(
        profile=profile,
        title="Task is started",
        body=f"You started the task {assignment.task.title}",
        kind="task",
    )

    return redirect("user_task_detail", task_id=task_id)

@login_required(login_url='login')
def user_task_review(request, task_id):
    if request.method != "POST":
        messages.error(request, "Invalid request.")
        return redirect("user_task_detail", task_id=task_id)

    profile = get_request_profile(request)

    if not profile:
        messages.error(request, "Your user does not have a profile.")
        return redirect("user_tasks")

    task = get_object_or_404(Task, id=task_id)

    if task.task_leader_id != profile.id:
        messages.error(request, "Only task leader can move this task to review.")
        return redirect("user_task_detail", task_id=task_id)

    if task.status == "cancelled":
        messages.error(request, "Cancelled task cannot be moved to review.")
        return redirect("user_task_detail", task_id=task_id)

    if task.status == "completed":
        messages.error(request, "Completed task cannot be moved to review.")
        return redirect("user_task_detail", task_id=task_id)

    if task.status == "review":
        messages.error(request, "Task is already in review.")
        return redirect("user_task_detail", task_id=task_id)

    task.status = "review"
    task.save(update_fields=["status", "updated"])
    for attach in TaskAssignment.objects.filter(task__id=task_id):
        create_notification(
            profile=attach.profile,
            title="Task is moved to review",
            body=f"Task {task.title} is moved to review by the leader {task.task_leader.name} {task.task_leader.surname}",
            kind="task",
        )

    messages.success(request, "Task moved to review successfully.")
    return redirect("user_task_detail", task_id=task_id)


def user_task_add_comment(request, task_id):
    if not request.user.is_authenticated:
        return JsonResponse({
            "success": False,
            "message": "You are not logged in.",
        }, status=403)
    if request.method != "POST":
        return JsonResponse({
            "success": False,
            "message": "Invalid request.",
        }, status=400)

    profile = get_request_profile(request)

    if not profile:
        return JsonResponse({
            "success": False,
            "message": "Your user does not have a profile.",
        }, status=403)

    task = get_object_or_404(Task, id=task_id)

    allowed, error_message = can_user_interact_with_task(task, profile)

    if not allowed:
        return JsonResponse({
            "success": False,
            "message": error_message,
        }, status=403)

    body = request.POST.get("body", "").strip()

    if not body:
        return JsonResponse({
            "success": False,
            "message": "Comment cannot be empty.",
        }, status=400)

    comment = TaskComment.objects.create(
        task=task,
        author=profile,
        body=body,
    )

    return JsonResponse({
        "success": True,
        "message": "Comment added successfully.",
        "comment": {
            "id": comment.id,
            "author": profile.full_name,
            "body": comment.body,
            "created": comment.created.strftime("%Y-%m-%d %H:%M"),
        }
    })

@login_required
def user_task_add_attachment(request, task_id):
    if request.method != "POST":
        return JsonResponse({
            "success": False,
            "message": "Invalid request.",
        }, status=400)

    profile = get_request_profile(request)

    if not profile:
        return JsonResponse({
            "success": False,
            "message": "Your user does not have a profile.",
        }, status=403)

    task = get_object_or_404(Task, id=task_id)

    allowed, error_message = can_user_interact_with_task(task, profile)

    if not allowed:
        return JsonResponse({
            "success": False,
            "message": error_message,
        }, status=403)

    file = request.FILES.get("file")

    if not file:
        return JsonResponse({
            "success": False,
            "message": "Please select a file.",
        }, status=400)

    attachment = TaskAttachment.objects.create(
        task=task,
        uploaded_by=profile,
        file=file,
    )

    return JsonResponse({
        "success": True,
        "message": "Attachment uploaded successfully.",
        "attachment": {
            "id": attachment.id,
            "name": attachment.file.name,
            "url": attachment.file.url,
            "uploaded_by": profile.full_name,
            "uploaded_at": attachment.uploaded_at.strftime("%Y-%m-%d %H:%M"),
        }
    })


def get_manageable_profile_queryset(request):
    profiles = Profile.objects.select_related(
        "user",
        "organization",
        "branch",
    )

    if request.user.is_superuser:
        return profiles

    request_profile = get_request_profile(request)

    if not request_profile:
        return profiles.none()

    if request_profile.role == "organization_admin":
        return profiles.filter(organization=request_profile.organization)

    if request_profile.role == "branch_admin":
        return profiles.filter(branch=request_profile.branch)

    return profiles.none()


def can_manage_profile(request, profile):
    if request.user.is_superuser:
        return True

    request_profile = get_request_profile(request)

    if not request_profile:
        return False

    if request_profile.role == "organization_admin":
        return profile.organization_id == request_profile.organization_id

    if request_profile.role == "branch_admin":
        return profile.branch_id == request_profile.branch_id

    return False


@login_required(login_url='login')
def profile_edit(request, pk):
    profile = get_object_or_404(
        get_manageable_profile_queryset(request),
        pk=pk,
    )

    request_profile = get_request_profile(request)

    organizations = Organization.objects.filter(is_active=True).order_by("name")

    if not request.user.is_superuser:
        if not request_profile:
            messages.error(request, "Your user does not have a profile.")
            return redirect("profile_list")

        if request_profile.role in ["organization_admin", "branch_admin"]:
            organizations = organizations.filter(id=request_profile.organization_id)

    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        first_name = request.POST.get("first_name", "").strip()
        last_name = request.POST.get("last_name", "").strip()
        email = request.POST.get("email", "").strip()

        name = request.POST.get("name", "").strip()
        surname = request.POST.get("surname", "").strip()
        middle_name = request.POST.get("middle_name", "").strip()
        phone = request.POST.get("phone", "").strip()
        pin = request.POST.get("pin", "").strip()
        role = request.POST.get("role", "").strip()

        organization_id = request.POST.get("organization") or None
        branch_id = request.POST.get("branch") or None
        photo = request.FILES.get("photo")

        if not username:
            messages.error(request, "Username is required.")
            return redirect("profile_edit", pk=profile.pk)

        username_exists = User.objects.filter(username=username).exclude(id=profile.user_id).exists()

        if username_exists:
            messages.error(request, "This username is already used.")
            return redirect("profile_edit", pk=profile.pk)

        if pin:
            pin_exists = Profile.objects.filter(pin=pin).exclude(id=profile.id).exists()

            if pin_exists:
                messages.error(request, "This PIN is already used.")
                return redirect("profile_edit", pk=profile.pk)

        organization = organizations.filter(id=organization_id).first()

        if not organization:
            messages.error(request, "Valid organization is required.")
            return redirect("profile_edit", pk=profile.pk)

        branch = Branch.objects.filter(
            id=branch_id,
            organization=organization,
            is_active=True,
        ).first()

        if not branch:
            messages.error(request, "Valid branch is required.")
            return redirect("profile_edit", pk=profile.pk)

        if not request.user.is_superuser:
            if request_profile.role == "branch_admin" and branch.id != request_profile.branch_id:
                messages.error(request, "You can edit profiles only inside your branch.")
                return redirect("profile_edit", pk=profile.pk)

        allowed_roles = ["organization_admin", "branch_admin", "leader", "member"]

        if role not in allowed_roles:
            role = "member"

        if not request.user.is_superuser:
            if request_profile.role == "branch_admin" and role in ["organization_admin", "branch_admin"]:
                messages.error(request, "Branch admin cannot create or edit admin roles.")
                return redirect("profile_edit", pk=profile.pk)

            if request_profile.role == "organization_admin" and role == "organization_admin":
                messages.error(request, "Organization admin cannot assign organization admin role.")
                return redirect("profile_edit", pk=profile.pk)

        user = profile.user
        link = provisioned_link(user)
        if link:
            try:
                oneface.update_user(
                    link.sub,
                    username=username,
                    first_name=first_name,
                    last_name=last_name,
                    email=email,
                )
            except oneface.OneFaceError as e:
                messages.error(request, str(e))
                return redirect("profile_edit", pk=profile.pk)

        user.username = username
        user.first_name = first_name
        user.last_name = last_name
        user.email = email
        user.save(update_fields=["username", "first_name", "last_name", "email"])

        profile.name = name
        profile.surname = surname
        profile.middle_name = middle_name
        profile.phone = phone
        profile.pin = pin
        profile.role = role
        profile.organization = organization
        profile.branch = branch

        if photo:
            profile.photo = photo

        profile.save()

        messages.success(request, "Profile updated successfully.")
        return redirect("profile_list")

    return render(request, "profiles/profile_edit.html", {
        "profile": profile,
        "organizations": organizations,
    })


@login_required(login_url='login')
def profile_delete(request, pk):
    if request.method != "POST":
        return JsonResponse({
            "success": False,
            "message": "Invalid delete request.",
        }, status=400)

    profile = get_object_or_404(
        get_manageable_profile_queryset(request),
        pk=pk,
    )

    if profile.user_id == request.user.id:
        return JsonResponse({
            "success": False,
            "message": "You cannot delete your own profile.",
        }, status=400)

    if profile.user.is_superuser:
        return JsonResponse({
            "success": False,
            "message": "Superuser profile cannot be deleted here.",
        }, status=400)

    username = profile.user.username

    user = profile.user
    user.delete()

    return JsonResponse({
        "success": True,
        "message": f"Profile '{username}' deleted successfully.",
    })


@login_required
def profile_reset_password(request, pk):
    if not request.user.is_superuser:
        return JsonResponse({
            "success": False,
            "message": "You are not logged in.",
        }, status=403)
    if request.method != "POST":
        return JsonResponse({
            "success": False,
            "message": "Invalid reset password request.",
        }, status=400)

    profile = get_object_or_404(
        get_manageable_profile_queryset(request),
        pk=pk,
    )

    if profile.user.is_superuser and not request.user.is_superuser:
        return JsonResponse({
            "success": False,
            "message": "You cannot reset superuser password.",
        }, status=403)

    default_password = "12345678"

    link = provisioned_link(profile.user)
    if link:
        try:
            oneface.update_user(link.sub, password=default_password)
        except oneface.OneFaceError as e:
            return JsonResponse({"success": False, "message": str(e)}, status=502)

    profile.user.set_password(default_password)
    profile.user.save(update_fields=["password"])

    return JsonResponse({
        "success": True,
        "message": f"Password reset successfully. New password: {default_password}",
        "default_password": default_password,
    })