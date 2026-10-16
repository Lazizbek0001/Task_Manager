import calendar
from datetime import date
from django.utils.translation import gettext as _
from django.db.models.functions import TruncMonth

from django.shortcuts import render
from django.http import JsonResponse
from django.urls import reverse
from home.models import CoinTransaction, CoinWallet, Prize, PrizeRedemption
from home.rewards import get_wallet
from home.views import can_manage_prizes, get_manageable_redemption_queryset, get_request_profile
from organizations.models import Branch
from profiles.models import Profile
from django.core.paginator import Paginator
from django.db.models import Q, Count, Sum
from django.utils import timezone
from taskapp.models import Task, TaskAssignment
from taskapp.deadlines import (
    assignment_tab_counts,
    filter_assignments_by_due,
    filter_tasks_by_due,
    task_tab_counts,
)
from home.helpers import role_management

from django.http import JsonResponse
from django.urls import reverse

from organizations.models import Branch


def branches_json(request):
    if not request.user.is_authenticated:
        return JsonResponse({
            "success": False,
            "message": _("Forbidden"),
        }, status=403)

    access, sup = role_management(request)

    organization_id = request.GET.get("organization_id")


    try:
        if organization_id:
            organization_id = int(organization_id)
    except (TypeError, ValueError):
        return JsonResponse({
            "success": False,
            "message": _("Invalid organization id."),
        }, status=400)

    branches = (
        Branch.objects
        .filter(is_active=True)
        .select_related("organization")
        .order_by("organization__name", "name")
    )

    if sup:
        branches = branches.filter(organization_id=organization_id) if organization_id else branches.all()

    elif isinstance(access, dict) and access.get("org"):
        if organization_id:
            if access['org'] != int(organization_id):
                return JsonResponse({
                "success": False,
                "message": _("Forbidden"),
            }, status=403)
        branch_id = access.get("branch")
            
        if branch_id:
            branches = branches.filter(id=branch_id)
        else:
            branches = branches.filter(organization_id=access['org'])

    else:
        return JsonResponse({
            "success": False,
            "message": _("Forbidden"),
        }, status=403)

    data = [
        {
            "id": branch.id,
            "name": branch.name,
            "address": branch.address or "-",
            "organization_id": branch.organization_id,
            "organization": branch.organization.name if branch.organization else "-",
            "is_active": branch.is_active,
            "created": branch.created.strftime("%Y-%m-%d %H:%M"),
            "edit_url": reverse("branch_edit", args=[branch.id]),
            "delete_url": reverse("branch_delete", args=[branch.id]),
        }
        for branch in branches
    ]

    return JsonResponse({
        "success": True,
        "branches": data,
    })


def profile_list_json(request):
    if not request.user.is_authenticated:
        return JsonResponse({"data": _("Forbidden"), 'status': 403})
    access, sup = role_management(request)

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
        .all().order_by("-created")
    )
    if sup:
        pass
    elif access['org']:
        if access["branch"]:
            profiles = profiles.filter(branch__id=access["branch"])
        else:
            profiles = profiles.filter(organization__id=access['org'])
    else:
        return JsonResponse({"data": _("Forbidden"), 'status': 403})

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
            "edit_url": reverse("profile_edit", args=[profile.id]),
            "delete_url": reverse("profile_delete", args=[profile.id]),
            "reset_password_url": reverse("profile_reset_password", args=[profile.id]),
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
    if not request.user.is_authenticated:
        return JsonResponse({"data": _("Forbidden"), 'status': 403})
    access, sup = role_management(request)
    organization_id = request.GET.get("organization_id")
    branch_id = request.GET.get("branch_id")
    status = request.GET.get("status", "").strip()
    priority = request.GET.get("priority", "").strip()
    due = request.GET.get("due", "").strip()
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
    if sup:
        pass
    
    elif access['org']:
        if access["branch"]:
            tasks = tasks.filter(branch__id=access["branch"])
        else:
            tasks = tasks.filter(organization__id=access['org'])
    else:
        return JsonResponse({"data": _("Forbidden"), 'status': 403})

    if organization_id:
        tasks = tasks.filter(organization_id=organization_id)

    if branch_id:
        tasks = tasks.filter(branch_id=branch_id)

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

    # Tab counters ignore the status/deadline filters, like the tabs themselves.
    tab_counts = task_tab_counts(tasks)

    if status:
        tasks = tasks.filter(status=status)

    if due:
        tasks = filter_tasks_by_due(tasks, due)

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
            "extended_date": task.extended_date.strftime("%Y-%m-%d") if task.extended_date else "-",
            "edit_url": reverse("task_edit", args=[task.id]),

            "assign_url": reverse("task_assign", args=[task.id]),
            "cancel_url": reverse("task_cancel", args=[task.id]),
            "complete_url": reverse("task_complete", args=[task.id]),
            "delete_url": reverse("task_delete", args=[task.id]),
            "reject_url": reverse("task_reject_review", args=[task.id]),
        })

    return JsonResponse({
        "tasks": data,
        "tab_counts": tab_counts,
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




def prize_list_json(request):
    profile = get_request_profile(request)

    search = request.GET.get("search", "").strip()
    status = request.GET.get("status", "").strip()
    page_number = request.GET.get("page", 1)
    per_page = request.GET.get("per_page", 9)

    try:
        per_page = int(per_page)
    except ValueError:
        per_page = 9

    if per_page not in [6, 9, 12, 24]:
        per_page = 9

    prizes = (
        Prize.objects
        .select_related("organization", "branch", "created_by")
        .order_by("cost", "name")
    )

    if request.user.is_superuser:
        pass

    elif profile:
        prizes = prizes.filter(
            organization=profile.organization,
        )

        if profile.role not in ["organization_admin", "branch_admin"]:
            prizes = prizes.filter(is_active=True)

        if profile.role == "branch_admin":
            prizes = prizes.filter(branch=profile.branch)

        elif profile.role not in ["organization_admin"]:
            if profile.branch:
                prizes = prizes.filter(branch=profile.branch)

    else:
        prizes = prizes.none()

    if search:
        prizes = prizes.filter(
            Q(name__icontains=search)
            | Q(description__icontains=search)
            | Q(branch__name__icontains=search)
            | Q(organization__name__icontains=search)
        )

    if status == "active":
        prizes = prizes.filter(is_active=True)

    elif status == "inactive":
        prizes = prizes.filter(is_active=False)

    elif status == "available":
        prizes = prizes.filter(is_active=True, stock__gt=0)

    elif status == "out_of_stock":
        prizes = prizes.filter(stock__lte=0)

    paginator = Paginator(prizes, per_page)
    page_obj = paginator.get_page(page_number)

    wallet = None
    wallet_balance = 0

    if profile:
        wallet = get_wallet(profile)
        wallet_balance = wallet.balance

    can_manage = can_manage_prizes(request)

    data = []

    for prize in page_obj.object_list:
        can_redeem = False
        not_enough_coins = False

        if profile and prize.is_active and prize.stock > 0:
            if wallet_balance >= prize.cost:
                can_redeem = True
            else:
                not_enough_coins = True

        data.append({
            "id": prize.id,
            "name": prize.name,
            "description": prize.description or _("No description."),
            "cost": prize.cost,
            "stock": prize.stock,
            "is_active": prize.is_active,
            "is_available": prize.is_available,

            "organization": prize.organization.name if prize.organization else "-",
            "branch": prize.branch.name if prize.branch else "-",

            "image": prize.image.url if prize.image else None,

            "can_redeem": can_redeem,
            "not_enough_coins": not_enough_coins,

            "edit_url": reverse("prize_edit", args=[prize.id]),
            "delete_url": reverse("prize_delete", args=[prize.id]),
            "redeem_url": reverse("prize_redeem", args=[prize.id]),
        })

    return JsonResponse({
        "success": True,
        "prizes": data,
        "wallet": {
            "balance": wallet_balance,
        },
        "can_manage": can_manage,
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

def prize_history_json(request):
    profile = get_request_profile(request)

    if not profile:
        return JsonResponse({
            "success": False,
            "message": _("Your user does not have a profile."),
        }, status=403)

    status = request.GET.get("status", "").strip()
    page_number = request.GET.get("page", 1)
    per_page = request.GET.get("per_page", 10)

    try:
        per_page = int(per_page)
    except ValueError:
        per_page = 10

    if per_page not in [5, 10, 20, 50]:
        per_page = 10

    redemptions = (
        PrizeRedemption.objects
        .filter(profile=profile)
        .select_related(
            "prize",
            "prize__organization",
            "prize__branch",
            "reviewed_by",
            "reviewed_by__user",
        )
        .order_by("-created")
    )

    if status:
        redemptions = redemptions.filter(status=status)

    paginator = Paginator(redemptions, per_page)
    page_obj = paginator.get_page(page_number)

    data = []

    for redemption in page_obj.object_list:
        prize = redemption.prize

        data.append({
            "id": redemption.id,

            "prize_id": prize.id,
            "prize_name": prize.name,
            "prize_image": prize.image.url if prize.image else None,

            "organization": prize.organization.name if prize.organization else "-",
            "branch": prize.branch.name if prize.branch else "-",

            "cost": redemption.cost,

            "status": redemption.status,
            "status_display": redemption.get_status_display(),

            "note": redemption.note or "-",

            "created": redemption.created.strftime("%Y-%m-%d %H:%M"),

            "reviewed_by": redemption.reviewed_by.full_name if redemption.reviewed_by else "-",
            "reviewed_at": redemption.reviewed_at.strftime("%Y-%m-%d %H:%M") if redemption.reviewed_at else "-",
        })

    return JsonResponse({
        "success": True,
        "redemptions": data,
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


def prize_redemption_list_json(request):
    if not can_manage_prizes(request):
        return JsonResponse({
            "success": False,
            "message": _("You do not have permission to view prize redemptions."),
        }, status=403)

    status = request.GET.get("status", "").strip()
    search = request.GET.get("search", "").strip()

    page_number = request.GET.get("page", 1)
    per_page = request.GET.get("per_page", 10)

    try:
        per_page = int(per_page)
    except ValueError:
        per_page = 10

    if per_page not in [5, 10, 20, 50]:
        per_page = 10

    redemptions = (
        get_manageable_redemption_queryset(request)
        .order_by("-created")
    )

    if status:
        redemptions = redemptions.filter(status=status)

    if search:
        redemptions = redemptions.filter(
            Q(profile__user__username__icontains=search)
            | Q(profile__name__icontains=search)
            | Q(profile__surname__icontains=search)
            | Q(profile__middle_name__icontains=search)
            | Q(profile__phone__icontains=search)
            | Q(profile__pin__icontains=search)
            | Q(prize__name__icontains=search)
            | Q(prize__description__icontains=search)
            | Q(prize__organization__name__icontains=search)
            | Q(prize__branch__name__icontains=search)
        ).distinct()

    paginator = Paginator(redemptions, per_page)
    page_obj = paginator.get_page(page_number)

    data = []

    for redemption in page_obj.object_list:
        prize = redemption.prize
        profile = redemption.profile

        data.append({
            "id": redemption.id,

            "profile_id": profile.id,
            "profile_full_name": profile.full_name,
            "profile_username": profile.user.username,
            "profile_phone": profile.phone or "-",
            "profile_pin": profile.pin or "-",
            "profile_role": profile.get_role_display(),
            "profile_photo": profile.photo.url if profile.photo else None,
            "profile_organization": profile.organization.name if profile.organization else "-",
            "profile_branch": profile.branch.name if profile.branch else "-",

            "prize_id": prize.id,
            "prize_name": prize.name,
            "prize_description": prize.description or _("No description."),
            "prize_image": prize.image.url if prize.image else None,
            "prize_organization": prize.organization.name if prize.organization else "-",
            "prize_branch": prize.branch.name if prize.branch else "-",

            "cost": redemption.cost,

            "status": redemption.status,
            "status_display": redemption.get_status_display(),

            "note": redemption.note or "-",

            "created": redemption.created.strftime("%Y-%m-%d %H:%M"),

            "reviewed_by": redemption.reviewed_by.full_name if redemption.reviewed_by else "-",
            "reviewed_at": redemption.reviewed_at.strftime("%Y-%m-%d %H:%M") if redemption.reviewed_at else "-",

            "approve_url": reverse("prize_redemption_approve", args=[redemption.id]),
            "reject_url": reverse("prize_redemption_reject", args=[redemption.id]),
        })

    return JsonResponse({
        "success": True,
        "redemptions": data,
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

def model_has_field(model, field_name):
    return any(field.name == field_name for field in model._meta.fields)

def get_task_end_date(task):
    extended_date = getattr(task, "extended_date", None)

    if extended_date:
        return extended_date

    return task.due_date

def get_dashboard_scope(request):
    profile = get_request_profile(request)

    tasks = Task.objects.select_related(
        "organization",
        "branch",
        "task_leader",
        "created_by",
    )

    profiles = Profile.objects.select_related(
        "user",
        "organization",
        "branch",
    )

    wallets = CoinWallet.objects.select_related(
        "profile",
        "profile__user",
        "profile__organization",
        "profile__branch",
    )

    assignments = TaskAssignment.objects.select_related(
        "task",
        "task__organization",
        "task__branch",
        "profile",
        "profile__user",
        "profile__organization",
        "profile__branch",
    )

    if request.user.is_superuser:
        return {
            "profile": profile,
            "scope_title": _("All system"),
            "tasks": tasks,
            "profiles": profiles,
            "wallets": wallets,
            "assignments": assignments,
            "is_admin_scope": True,
        }

    if not profile:
        return {
            "profile": None,
            "scope_title": _("No profile"),
            "tasks": Task.objects.none(),
            "profiles": Profile.objects.none(),
            "wallets": CoinWallet.objects.none(),
            "assignments": TaskAssignment.objects.none(),
            "is_admin_scope": False,
        }

    if profile.role == "organization_admin":
        return {
            "profile": profile,
            "scope_title": profile.organization.name if profile.organization else _("Organization"),
            "tasks": tasks.filter(organization=profile.organization),
            "profiles": profiles.filter(organization=profile.organization),
            "wallets": wallets.filter(profile__organization=profile.organization),
            "assignments": assignments.filter(task__organization=profile.organization),
            "is_admin_scope": True,
        }

    if profile.role == "branch_admin":
        return {
            "profile": profile,
            "scope_title": profile.branch.name if profile.branch else _("Branch"),
            "tasks": tasks.filter(branch=profile.branch),
            "profiles": profiles.filter(branch=profile.branch),
            "wallets": wallets.filter(profile__branch=profile.branch),
            "assignments": assignments.filter(task__branch=profile.branch),
            "is_admin_scope": True,
        }

    user_tasks = tasks.filter(
        Q(assignments__profile=profile) | Q(task_leader=profile)
    ).distinct()

    return {
        "profile": profile,
        "scope_title": _("My workspace"),
        "tasks": user_tasks,
        "profiles": profiles.filter(id=profile.id),
        "wallets": wallets.filter(profile=profile),
        "assignments": assignments.filter(profile=profile),
        "is_admin_scope": False,
    }


def parse_int(value, default=1):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def safe_date(value):
    if not value:
        return "-"

    return value.strftime("%Y-%m-%d")


def safe_datetime(value):
    if not value:
        return "-"

    return value.strftime("%Y-%m-%d %H:%M")


def serialize_task(task):
    end_date = get_task_end_date(task)
    extended_date = getattr(task, "extended_date", None)

    return {
        "id": task.id,
        "title": task.title,
        "description": task.description or "-",

        "organization": task.organization.name if task.organization else "-",
        "branch": task.branch.name if task.branch else "-",

        "status": task.status,
        "status_display": task.get_status_display(),

        "priority": task.priority,
        "priority_display": task.get_priority_display(),

        "task_leader": task.task_leader.full_name if task.task_leader else "-",
        "created_by": task.created_by.full_name if task.created_by else "-",

        "start_date": safe_date(task.start_date),
        "due_date": safe_date(task.due_date),
        "extended_date": safe_date(extended_date),

        # this is the real final/end date used by dashboard/calendar
        "end_date": safe_date(end_date),

        "created": safe_datetime(task.created),
    }

def pagination_payload(page_obj, paginator):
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



def dashboard_summary_json(request):
    scope = get_dashboard_scope(request)

    tasks = scope["tasks"]
    wallets = scope["wallets"]
    assignments = scope["assignments"]

    today = timezone.localdate()

    task_stats = {
        "total": tasks.count(),
        "new": tasks.filter(status="new").count(),
        "in_progress": tasks.filter(status="in_progress").count(),
        "review": tasks.filter(status="review").count(),
        "completed": tasks.filter(status="completed").count(),
        "cancelled": tasks.filter(status="cancelled").count(),
        "overdue": tasks.exclude(
            status__in=["completed", "cancelled"]
        ).filter(
            due_date__lt=today
        ).count(),
    }

    start_month = today.replace(day=1)

    months = []
    year = start_month.year
    month = start_month.month

    for _index in range(6):
        months.append(date(year, month, 1))

        month -= 1

        if month == 0:
            month = 12
            year -= 1

    months.reverse()

    has_completed_at = model_has_field(Task, "completed_at")

    if has_completed_at:
        completed_by_month_qs = (
            tasks
            .filter(
                status="completed",
                completed_at__isnull=False,
                completed_at__date__gte=months[0],
            )
            .annotate(month=TruncMonth("completed_at"))
            .values("month")
            .annotate(count=Count("id"))
            .order_by("month")
        )
    else:
        completed_by_month_qs = (
            tasks
            .filter(
                status="completed",
                updated__date__gte=months[0],
            )
            .annotate(month=TruncMonth("updated"))
            .values("month")
            .annotate(count=Count("id"))
            .order_by("month")
        )

    completed_map = {
        item["month"].date().replace(day=1): item["count"]
        for item in completed_by_month_qs
        if item["month"]
    }

    completed_months = []
    previous_count = None

    for month_date in months:
        count = completed_map.get(month_date, 0)

        if previous_count is None:
            difference = 0
            percent_change = 0
        else:
            difference = count - previous_count

            if previous_count == 0:
                percent_change = 100 if count > 0 else 0
            else:
                percent_change = round((difference / previous_count) * 100, 1)

        completed_months.append({
            "month": month_date.strftime("%Y-%m"),
            "label": month_date.strftime("%b %Y"),
            "count": count,
            "difference": difference,
            "percent_change": percent_change,
        })

        previous_count = count

    top_wallets = []

    for wallet in wallets.order_by("-balance", "-total_earned")[:7]:
        top_wallets.append({
            "profile_id": wallet.profile_id,
            "full_name": wallet.profile.full_name,
            "username": wallet.profile.user.username,
            "organization": wallet.profile.organization.name if wallet.profile.organization else "-",
            "branch": wallet.profile.branch.name if wallet.profile.branch else "-",
            "balance": wallet.balance,
            "total_earned": wallet.total_earned,
            "total_spent": wallet.total_spent,
        })

    top_task_people_qs = (
        assignments
        .filter(task__status="completed")
        .values(
            "profile_id",
            "profile__name",
            "profile__surname",
            "profile__middle_name",
            "profile__user__username",
            "profile__organization__name",
            "profile__branch__name",
        )
        .annotate(completed_tasks=Count("task_id", distinct=True))
        .order_by("-completed_tasks", "profile__surname", "profile__name")[:7]
    )

    top_task_people = []

    for item in top_task_people_qs:
        full_name = " ".join(filter(None, [
            item["profile__surname"],
            item["profile__name"],
            item["profile__middle_name"],
        ])) or item["profile__user__username"]

        top_task_people.append({
            "profile_id": item["profile_id"],
            "full_name": full_name,
            "username": item["profile__user__username"],
            "organization": item["profile__organization__name"] or "-",
            "branch": item["profile__branch__name"] or "-",
            "completed_tasks": item["completed_tasks"],
        })

    latest_tasks = [
        serialize_task(task)
        for task in tasks.order_by("-created")[:7]
    ]

    return JsonResponse({
        "success": True,
        "scope": {
            "title": scope["scope_title"],
            "is_admin_scope": scope["is_admin_scope"],
        },
        "task_stats": task_stats,
        "completed_months": completed_months,
        "top_wallets": top_wallets,
        "top_task_people": top_task_people,
        "latest_tasks": latest_tasks,
    })


def dashboard_top_wallets_json(request):
    scope = get_dashboard_scope(request)

    page_number = request.GET.get("page", 1)
    per_page = 20

    wallets = scope["wallets"].order_by("-balance", "-total_earned")

    paginator = Paginator(wallets, per_page)
    page_obj = paginator.get_page(page_number)

    data = []

    start_rank = page_obj.start_index() if paginator.count else 0

    for index, wallet in enumerate(page_obj.object_list, start=start_rank):
        data.append({
            "rank": index,
            "profile_id": wallet.profile_id,
            "full_name": wallet.profile.full_name,
            "username": wallet.profile.user.username,
            "organization": wallet.profile.organization.name if wallet.profile.organization else "-",
            "branch": wallet.profile.branch.name if wallet.profile.branch else "-",
            "balance": wallet.balance,
            "total_earned": wallet.total_earned,
            "total_spent": wallet.total_spent,
        })

    return JsonResponse({
        "success": True,
        "wallets": data,
        "pagination": pagination_payload(page_obj, paginator),
    })


def dashboard_top_task_people_json(request):
    scope = get_dashboard_scope(request)

    page_number = request.GET.get("page", 1)
    per_page = 20

    qs = (
        scope["assignments"]
        .filter(task__status="completed")
        .values(
            "profile_id",
            "profile__name",
            "profile__surname",
            "profile__middle_name",
            "profile__user__username",
            "profile__organization__name",
            "profile__branch__name",
        )
        .annotate(completed_tasks=Count("task_id", distinct=True))
        .order_by("-completed_tasks", "profile__surname", "profile__name")
    )

    paginator = Paginator(qs, per_page)
    page_obj = paginator.get_page(page_number)

    data = []

    start_rank = page_obj.start_index() if paginator.count else 0

    for index, item in enumerate(page_obj.object_list, start=start_rank):
        full_name = " ".join(filter(None, [
            item["profile__surname"],
            item["profile__name"],
            item["profile__middle_name"],
        ])) or item["profile__user__username"]

        data.append({
            "rank": index,
            "profile_id": item["profile_id"],
            "full_name": full_name,
            "username": item["profile__user__username"],
            "organization": item["profile__organization__name"] or "-",
            "branch": item["profile__branch__name"] or "-",
            "completed_tasks": item["completed_tasks"],
        })

    return JsonResponse({
        "success": True,
        "people": data,
        "pagination": pagination_payload(page_obj, paginator),
    })



def dashboard_calendar_json(request):
    scope = get_dashboard_scope(request)

    today = timezone.localdate()

    year = parse_int(request.GET.get("year"), today.year)
    month = parse_int(request.GET.get("month"), today.month)

    if month < 1 or month > 12:
        month = today.month

    try:
        _weekday, last_day = calendar.monthrange(year, month)
    except calendar.IllegalMonthError:
        year = today.year
        month = today.month
        _weekday, last_day = calendar.monthrange(year, month)

    start_date = date(year, month, 1)
    end_date = date(year, month, last_day)

    tasks = scope["tasks"]

    started_qs = (
        tasks
        .filter(start_date__gte=start_date, start_date__lte=end_date)
        .values("start_date")
        .annotate(count=Count("id"))
    )

    started_map = {
        item["start_date"]: item["count"]
        for item in started_qs
        if item["start_date"]
    }

    ended_map = {}

    for task in tasks:
        task_end_date = get_task_end_date(task)

        if not task_end_date:
            continue

        if start_date <= task_end_date <= end_date:
            ended_map[task_end_date] = ended_map.get(task_end_date, 0) + 1

    days = []

    for day in range(1, last_day + 1):
        current = date(year, month, day)

        started_count = started_map.get(current, 0)
        ended_count = ended_map.get(current, 0)

        days.append({
            "date": current.strftime("%Y-%m-%d"),
            "day": day,
            "weekday": current.strftime("%a"),
            "started_count": started_count,
            "ended_count": ended_count,
            "total_count": started_count + ended_count,
        })

    return JsonResponse({
        "success": True,
        "year": year,
        "month": month,
        "month_label": start_date.strftime("%B %Y"),
        "days": days,
    })



def dashboard_calendar_tasks_json(request):
    scope = get_dashboard_scope(request)

    date_value = request.GET.get("date", "").strip()
    task_type = request.GET.get("type", "all").strip()
    page_number = request.GET.get("page", 1)
    per_page = 10

    try:
        selected_date = date.fromisoformat(date_value)
    except ValueError:
        return JsonResponse({
            "success": False,
            "message": _("Invalid date."),
        }, status=400)

    tasks = scope["tasks"]

    if task_type == "start":
        tasks = tasks.filter(start_date=selected_date)

    elif task_type == "end":
        task_ids = [
            task.id
            for task in tasks
            if get_task_end_date(task) == selected_date
        ]

        tasks = tasks.filter(id__in=task_ids)

    else:
        task_ids = []

        for task in tasks:
            task_end_date = get_task_end_date(task)

            if task.start_date == selected_date or task_end_date == selected_date:
                task_ids.append(task.id)

        tasks = tasks.filter(id__in=task_ids)

    tasks = tasks.order_by("-created")

    paginator = Paginator(tasks, per_page)
    page_obj = paginator.get_page(page_number)

    data = []

    for task in page_obj.object_list:
        task_end_date = get_task_end_date(task)

        item = serialize_task(task)
        item["matched_start"] = task.start_date == selected_date
        item["matched_end"] = task_end_date == selected_date
        data.append(item)

    return JsonResponse({
        "success": True,
        "date": selected_date.strftime("%Y-%m-%d"),
        "type": task_type,
        "tasks": data,
        "pagination": pagination_payload(page_obj, paginator),
    })


def dashboard_latest_tasks_json(request):
    scope = get_dashboard_scope(request)

    page_number = request.GET.get("page", 1)
    per_page = 10

    tasks = scope["tasks"].order_by("-created")

    paginator = Paginator(tasks, per_page)
    page_obj = paginator.get_page(page_number)

    data = [
        serialize_task(task)
        for task in page_obj.object_list
    ]

    return JsonResponse({
        "success": True,
        "tasks": data,
        "pagination": pagination_payload(page_obj, paginator),
    })


def format_date(value):
    if not value:
        return "-"

    return value.strftime("%Y-%m-%d")


def format_datetime(value):
    if not value:
        return "-"

    return value.strftime("%Y-%m-%d %H:%M")


def paginate_queryset(queryset, request, default_per_page=10):
    page_number = request.GET.get("page", 1)
    per_page = request.GET.get("per_page", default_per_page)

    try:
        per_page = int(per_page)
    except ValueError:
        per_page = default_per_page

    if per_page not in [5, 10, 20, 50]:
        per_page = default_per_page

    paginator = Paginator(queryset, per_page)
    page_obj = paginator.get_page(page_number)

    return paginator, page_obj


def pagination_payload(page_obj, paginator):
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


def get_task_effective_end_date(task):
    extended_date = getattr(task, "extended_date", None)

    if extended_date:
        return extended_date

    return task.due_date


def serialize_user_task(task):
    end_date = get_task_effective_end_date(task)

    return {
        "id": task.id,
        "title": task.title,
        "description": task.description or "-",

        "organization": task.organization.name if task.organization else "-",
        "branch": task.branch.name if task.branch else "-",

        "status": task.status,
        "status_display": task.get_status_display(),

        "priority": task.priority,
        "priority_display": task.get_priority_display(),

        "task_leader": task.task_leader.full_name if task.task_leader else "-",
        "created_by": task.created_by.full_name if task.created_by else "-",

        "start_date": format_date(task.start_date),
        "due_date": format_date(task.due_date),
        "extended_date": format_date(getattr(task, "extended_date", None)),
        "end_date": format_date(end_date),

        "created": format_datetime(task.created),

        "detail_url": reverse("user_task_detail", args=[task.id]),
    }


def user_task_assignments_json(request):
    profile = get_request_profile(request)

    if not profile:
        return JsonResponse({
            "success": False,
            "message": _("Your user does not have a profile."),
        }, status=403)

    status = request.GET.get("status", "").strip()
    search = request.GET.get("search", "").strip()

    assignments = (
        TaskAssignment.objects
        .filter(profile=profile)
        .select_related(
            "task",
            "task__organization",
            "task__branch",
            "task__task_leader",
            "task__created_by",
        )
        .order_by("-assigned_at")
    )

    if search:
        assignments = assignments.filter(
            Q(task__title__icontains=search)
            | Q(task__description__icontains=search)
            | Q(task__organization__name__icontains=search)
            | Q(task__branch__name__icontains=search)
            | Q(task__task_leader__name__icontains=search)
            | Q(task__task_leader__surname__icontains=search)
            | Q(task__task_leader__middle_name__icontains=search)
        )

    # Tab counters ignore the status/deadline filters, like the tabs themselves.
    tab_counts = assignment_tab_counts(assignments)

    if status:
        assignments = assignments.filter(status=status)

    due = request.GET.get("due", "").strip()
    if due:
        assignments = filter_assignments_by_due(assignments, due)

    paginator, page_obj = paginate_queryset(assignments, request)

    data = []

    for assignment in page_obj.object_list:
        task = assignment.task
        task_data = serialize_user_task(task)

        task_is_locked = task.status in ["completed", "cancelled", "review"]

        data.append({
            "assignment_id": assignment.id,
            "assignment_status": assignment.status,
            "assignment_status_display": assignment.get_status_display(),

            "assigned_at": format_datetime(assignment.assigned_at),
            "accepted_at": format_datetime(getattr(assignment, "accepted_at", None)),
            "started_at": format_datetime(getattr(assignment, "started_at", None)),
            "done_at": format_datetime(getattr(assignment, "done_at", None)),

            "can_accept": assignment.status == "assigned" and not task_is_locked,
            "can_start": assignment.status == "accepted" and not task_is_locked,

            "accept_url": reverse("user_task_accept", args=[task.id]),
            "start_url": reverse("user_task_start", args=[task.id]),

            "task": task_data,
        })

    return JsonResponse({
        "success": True,
        "assignments": data,
        "tab_counts": tab_counts,
        "pagination": pagination_payload(page_obj, paginator),
    })



def user_leading_tasks_json(request):
    profile = get_request_profile(request)

    if not profile:
        return JsonResponse({
            "success": False,
            "message": _("Your user does not have a profile."),
        }, status=403)

    status = request.GET.get("status", "").strip()
    search = request.GET.get("search", "").strip()

    tasks = (
        Task.objects
        .filter(task_leader=profile)
        .select_related("organization", "branch", "created_by", "task_leader")
        .prefetch_related("assignments", "assignments__profile", "assignments__profile__user")
        .order_by("-created")
    )

    if status:
        tasks = tasks.filter(status=status)

    if search:
        tasks = tasks.filter(
            Q(title__icontains=search)
            | Q(description__icontains=search)
            | Q(organization__name__icontains=search)
            | Q(branch__name__icontains=search)
            | Q(created_by__name__icontains=search)
            | Q(created_by__surname__icontains=search)
            | Q(created_by__middle_name__icontains=search)
        )

    paginator, page_obj = paginate_queryset(tasks, request)

    data = []

    for task in page_obj.object_list:
        assignments = task.assignments.all()

        task_data = serialize_user_task(task)

        task_data.update({
            "assignees_count": assignments.count(),
            "accepted_count": assignments.filter(status__in=["accepted", "in_progress", "done"]).count(),
            "started_count": assignments.filter(status__in=["in_progress", "done"]).count(),
            "done_count": assignments.filter(status="done").count(),
        })

        data.append(task_data)

    return JsonResponse({
        "success": True,
        "leading_tasks": data,
        "pagination": pagination_payload(page_obj, paginator),
    })