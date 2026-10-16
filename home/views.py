# core/views.py
import json
import time

from django.utils.translation import gettext as _, get_language
from django.views.decorators.http import require_POST
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.utils import timezone

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render, redirect
from notifications.services import create_notification
from home.models import Prize, PrizeRedemption
from home.rewards import get_wallet, refund_coins, spend_coins
from organizations.models import Branch, Organization
from profiles.models import Profile
from django.urls import reverse
from django.conf import settings
from home.assistant import AssistantUnavailable, ask_assistant, clean_history


def build_absolute_site_url(path):
    site_url = getattr(settings, "SITE_URL", "").rstrip("/")

    if not site_url:
        return path

    return f"{site_url}{path}"

def get_request_profile(request):
    if request.user.is_superuser:
        return None

    try:
        return request.user.profile
    except Profile.DoesNotExist:
        return None


def get_manageable_prize_queryset(request):
    prizes = (
        Prize.objects
        .select_related(
            "organization",
            "branch",
            "created_by",
            "created_by__user",
        )
    )

    if request.user.is_superuser:
        return prizes

    profile = get_request_profile(request)

    if not profile:
        return prizes.none()

    if profile.role == "organization_admin":
        return prizes.filter(organization=profile.organization)

    if profile.role == "branch_admin":
        return prizes.filter(branch=profile.branch)

    return prizes.none()



def can_manage_prizes(request):
    if request.user.is_superuser:
        return True

    profile = get_request_profile(request)

    if not profile:
        return False

    return profile.role in ["organization_admin", "branch_admin"]

def get_prize_organizations_for_user(request):
    organizations = Organization.objects.filter(is_active=True).order_by("name")

    if request.user.is_superuser:
        return organizations

    profile = get_request_profile(request)

    if not profile:
        return organizations.none()

    if profile.role in ["organization_admin", "branch_admin"]:
        return organizations.filter(id=profile.organization_id)

    return organizations.none()

def resolve_prize_scope(request, organization_id, branch_id):
    profile = get_request_profile(request)

    organization = None
    branch = None

    if request.user.is_superuser:
        organization = Organization.objects.filter(
            id=organization_id,
            is_active=True,
        ).first()

        branch = Branch.objects.filter(
            id=branch_id,
            organization=organization,
            is_active=True,
        ).first() if organization and branch_id else None

    elif profile and profile.role == "organization_admin":
        organization = profile.organization

        branch = Branch.objects.filter(
            id=branch_id,
            organization=organization,
            is_active=True,
        ).first() if branch_id else None

    elif profile and profile.role == "branch_admin":
        organization = profile.organization
        branch = profile.branch

    return organization, branch


def home(request):
    return render(request, "home.html")


ASSISTANT_RATE_LIMIT = 15
ASSISTANT_RATE_WINDOW = 600  # seconds


@require_POST
def assistant_chat(request):
    now = time.time()
    recent = [ts for ts in request.session.get("assistant_calls", []) if now - ts < ASSISTANT_RATE_WINDOW]
    if len(recent) >= ASSISTANT_RATE_LIMIT:
        return JsonResponse({"success": False, "message": _("Too many questions. Please try again in a few minutes.")}, status=429)

    try:
        payload = json.loads(request.body or b"{}")
    except ValueError:
        return JsonResponse({"success": False, "message": _("Invalid request.")}, status=400)

    history = clean_history(payload.get("messages") or [])
    if not history or history[-1]["role"] != "user":
        return JsonResponse({"success": False, "message": _("Please type a question.")}, status=400)

    recent.append(now)
    request.session["assistant_calls"] = recent

    try:
        answer = ask_assistant(history, get_language())
    except AssistantUnavailable:
        return JsonResponse({"success": False, "message": _("The AI assistant is not available right now. Please try again later.")}, status=503)

    return JsonResponse({"success": True, "answer": answer})

@login_required(login_url='login')
def dashboard(request):
    return render(request, "dashboard.html")


def login_page(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")

        user = authenticate(request, username=username, password=password)

        if user is None:
            messages.error(request, _("Invalid username or password."))
            return redirect("login")

        login(request, user)
        messages.success(request, _("You logged in successfully."))
        return redirect("dashboard")

    return render(request, "login.html")

@login_required(login_url='login')
def logout_page(request):
    logout(request)
    messages.success(request, _("You logged out successfully."))
    return redirect("login")

@login_required(login_url='login')
def prize_list(request):
    profile = get_request_profile(request)

    wallet = None

    if profile:
        wallet = get_wallet(profile)

    return render(request, "rewards/prize_list.html", {
        "wallet": wallet,
        "can_manage": can_manage_prizes(request),
    })

@login_required(login_url="login")
def prize_create(request):
    if not can_manage_prizes(request):
        messages.error(request, _("You do not have permission to add prizes."))
        return redirect("prize_list")

    profile = get_request_profile(request)
    organizations = get_prize_organizations_for_user(request)

    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        description = request.POST.get("description", "").strip()
        cost = request.POST.get("cost")
        stock = request.POST.get("stock")
        organization_id = request.POST.get("organization") or None
        branch_id = request.POST.get("branch") or None
        image = request.FILES.get("image")
        is_active = request.POST.get("is_active") == "on"

        if not name:
            messages.error(request, _("Prize name is required."))
            return redirect("prize_create")

        try:
            cost = int(cost)
        except (TypeError, ValueError):
            messages.error(request, _("Coin price must be a number."))
            return redirect("prize_create")

        try:
            stock = int(stock)
        except (TypeError, ValueError):
            stock = 0

        if cost <= 0:
            messages.error(request, _("Coin price must be greater than zero."))
            return redirect("prize_create")

        if stock < 0:
            messages.error(request, _("Stock cannot be negative."))
            return redirect("prize_create")

        organization, branch = resolve_prize_scope(
            request=request,
            organization_id=organization_id,
            branch_id=branch_id,
        )

        if not organization:
            messages.error(request, _("Organization is required."))
            return redirect("prize_create")

        if not branch:
            messages.error(request, _("Branch is required."))
            return redirect("prize_create")

        if branch.organization_id != organization.id:
            messages.error(request, _("Selected branch does not belong to selected organization."))
            return redirect("prize_create")

        Prize.objects.create(
            organization=organization,
            branch=branch,
            created_by=profile,
            name=name,
            description=description,
            cost=cost,
            stock=stock,
            image=image,
            is_active=is_active,
        )

        messages.success(request, _("Prize created successfully."))
        return redirect("prize_list")

    return render(request, "rewards/prize_form.html", {
        "prize": None,
        "organizations": organizations,
        "page_title": "Create Prize",
        "submit_text": "Create Prize",
    })


@login_required(login_url="login")
def prize_edit(request, pk):
    if not can_manage_prizes(request):
        messages.error(request, _("You do not have permission to edit prizes."))
        return redirect("prize_list")

    prize = get_object_or_404(get_manageable_prize_queryset(request), pk=pk)
    organizations = get_prize_organizations_for_user(request)

    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        description = request.POST.get("description", "").strip()
        cost = request.POST.get("cost")
        stock = request.POST.get("stock")
        organization_id = request.POST.get("organization") or None
        branch_id = request.POST.get("branch") or None
        image = request.FILES.get("image")
        is_active = request.POST.get("is_active") == "on"

        if not name:
            messages.error(request, _("Prize name is required."))
            return redirect("prize_edit", pk=prize.pk)

        try:
            cost = int(cost)
        except (TypeError, ValueError):
            messages.error(request, _("Coin price must be a number."))
            return redirect("prize_edit", pk=prize.pk)

        try:
            stock = int(stock)
        except (TypeError, ValueError):
            stock = 0

        if cost <= 0:
            messages.error(request, _("Coin price must be greater than zero."))
            return redirect("prize_edit", pk=prize.pk)

        if stock < 0:
            messages.error(request, _("Stock cannot be negative."))
            return redirect("prize_edit", pk=prize.pk)

        organization, branch = resolve_prize_scope(
            request=request,
            organization_id=organization_id,
            branch_id=branch_id,
        )

        if not organization:
            messages.error(request, _("Organization is required."))
            return redirect("prize_edit", pk=prize.pk)

        if not branch:
            messages.error(request, _("Branch is required."))
            return redirect("prize_edit", pk=prize.pk)

        if branch.organization_id != organization.id:
            messages.error(request, _("Selected branch does not belong to selected organization."))
            return redirect("prize_edit", pk=prize.pk)

        prize.organization = organization
        prize.branch = branch
        prize.name = name
        prize.description = description
        prize.cost = cost
        prize.stock = stock
        prize.is_active = is_active

        if image:
            prize.image = image

        prize.save()

        messages.success(request, _("Prize updated successfully."))
        return redirect("prize_list")

    return render(request, "rewards/prize_form.html", {
        "prize": prize,
        "organizations": organizations,
        "page_title": "Edit Prize",
        "submit_text": "Save Changes",
    })


@login_required(login_url='login')
def prize_delete(request, pk):
    prize = get_object_or_404(get_manageable_prize_queryset(request), pk=pk)

    if request.method != "POST":
        messages.error(request, _("Invalid delete request."))
        return redirect("prize_list")

    prize.delete()

    messages.success(request, _("Prize deleted successfully."))
    return redirect("prize_list")

@login_required(login_url='login')
def prize_redeem(request, pk):
    profile = get_request_profile(request)

    if not profile:
        messages.error(request, _("Your user does not have a profile."))
        return redirect("prize_list")

    if request.method != "POST":
        messages.error(request, _("Invalid redeem request."))
        return redirect("prize_list")

    prize = get_object_or_404(
        Prize.objects.select_related("organization", "branch"),
        pk=pk,
        is_active=True,
        organization=profile.organization,
        branch=profile.branch,
    )

    if prize.stock <= 0:
        messages.error(request, _("This prize is out of stock."))
        return redirect("prize_list")

    wallet = get_wallet(profile)

    if wallet.balance < prize.cost:
        messages.error(request, _("You do not have enough coins."))
        return redirect("prize_list")

    spend_coins(
        profile=profile,
        amount=prize.cost,
        reason=f"Prize request: {prize.name}",
    )

    prize.stock -= 1
    prize.save(update_fields=["stock", "updated"])

    PrizeRedemption.objects.create(
        profile=profile,
        prize=prize,
        cost=prize.cost,
        status="pending",
    )
    create_notification(
        profile=profile,
        title="Prize requested",
        body=f"You requested a {prize.name} for {prize.cost} coins",
        kind="prize",
    )

    messages.success(request, _("Prize request sent successfully."))
    return redirect("prize_list")



@login_required(login_url='login')
def prize_history(request):
    profile = get_request_profile(request)

    if not profile:
        messages.error(request, _("Your user does not have a profile."))
        return redirect("prize_list")

    return render(request, "rewards/prize_history.html")

def get_manageable_redemption_queryset(request):
    redemptions = (
        PrizeRedemption.objects
        .select_related(
            "profile",
            "profile__user",
            "prize",
            "prize__organization",
            "prize__branch",
            "reviewed_by",
            "reviewed_by__user",
        )
    )

    if request.user.is_superuser:
        return redemptions

    profile = get_request_profile(request)

    if not profile:
        return redemptions.none()

    if profile.role == "organization_admin":
        return redemptions.filter(prize__organization=profile.organization)

    if profile.role == "branch_admin":
        return redemptions.filter(prize__branch=profile.branch)

    return redemptions.none()

@login_required
@transaction.atomic
def prize_redemption_approve(request, pk):
    if not request.user.is_authenticated:
        return JsonResponse({"data": _("Forbidden"), 'status': 403})
    if request.method != "POST":
        return JsonResponse({
            "success": False,
            "message": _("Invalid approve request."),
        }, status=400)

    redemption = get_object_or_404(
        get_manageable_redemption_queryset(request).select_for_update(),
        pk=pk,
    )

    if redemption.status != "pending":
        return JsonResponse({
            "success": False,
            "message": _("Only pending prize requests can be approved."),
        }, status=400)

    admin_profile = get_request_profile(request)
    if request.user.is_superuser:
        pass
    elif admin_profile.role == 'member':
        return JsonResponse({
            "success": False,
            "message": _("You cant approve it because you are not admin."),
        }, status=400)
    
    note = request.POST.get("note", "").strip()

    redemption.status = "approved"
    redemption.reviewed_by = admin_profile
    redemption.reviewed_at = timezone.now()

    if note:
        redemption.note = note

    redemption.save(update_fields=[
        "status",
        "reviewed_by",
        "reviewed_at",
        "note",
    ])
    create_notification(
        profile=redemption.profile,
        title="Prize is approved",
        body=f"{redemption.prize.name} is approved for {redemption.cost} coins",
        kind="prize",
    )

    return JsonResponse({
        "success": True,
        "message": _("Prize request approved successfully."),
        "redemption": {
            "id": redemption.id,
            "status": redemption.status,
            "status_display": redemption.get_status_display(),
            "reviewed_by": admin_profile.full_name if admin_profile else "Superuser",
            "reviewed_at": redemption.reviewed_at.strftime("%Y-%m-%d %H:%M"),
            "note": redemption.note or "-",
        }
    })


@login_required
@transaction.atomic
def prize_redemption_reject(request, pk):
    if not request.user.is_authenticated:
        return JsonResponse({"data": _("Forbidden"), 'status': 403})
    if request.method != "POST":
        return JsonResponse({
            "success": False,
            "message": _("Invalid reject request."),
        }, status=400)

    redemption = get_object_or_404(
        get_manageable_redemption_queryset(request).select_for_update(),
        pk=pk,
    )

    if redemption.status != "pending":
        return JsonResponse({
            "success": False,
            "message": _("Only pending prize requests can be rejected."),
        }, status=400)

    note = request.POST.get("note", "").strip()

    if not note:
        return JsonResponse({
            "success": False,
            "message": _("Reject note is required."),
        }, status=400)

    admin_profile = get_request_profile(request)
    if request.user.is_superuser:
        pass
    elif admin_profile.role == 'member':
        return JsonResponse({
            "success": False,
            "message": _("You cant approve it because you are not admin."),
        }, status=400)

    prize = redemption.prize
    prize.stock += 1
    prize.save(update_fields=["stock", "updated"])

    refund_coins(
        profile=redemption.profile,
        amount=redemption.cost,
        reason=f"Prize request rejected: {prize.name}",
    )

    redemption.status = "rejected"
    redemption.reviewed_by = admin_profile
    redemption.reviewed_at = timezone.now()
    redemption.note = note

    redemption.save(update_fields=[
        "status",
        "reviewed_by",
        "reviewed_at",
        "note",
    ])
    create_notification(
        profile=redemption.profile,
        title="Prize is rejected",
        body=f"Prize {prize.name} for {prize.cost} coins is rejected",
        kind="prize",
    )

    return JsonResponse({
        "success": True,
        "message": _("Prize request rejected. Coins were refunded."),
        "redemption": {
            "id": redemption.id,
            "status": redemption.status,
            "status_display": redemption.get_status_display(),
            "reviewed_by": admin_profile.full_name if admin_profile else "Superuser",
            "reviewed_at": redemption.reviewed_at.strftime("%Y-%m-%d %H:%M"),
            "note": redemption.note,
        }
    })


@login_required(login_url='login')
def prize_redemption_list(request):
    if not can_manage_prizes(request):
        messages.error(request, _("You do not have permission to view prize redemptions."))
        return redirect("prize_list")

    return render(request, "rewards/prize_redemption_list.html")