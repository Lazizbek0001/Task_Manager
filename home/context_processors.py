from home.models import CoinWallet


def coin_balance(request):
    balance = 0

    if request.user.is_authenticated and not request.user.is_superuser:
        profile = getattr(request.user, "profile", None)

        if profile:
            wallet, created = CoinWallet.objects.get_or_create(profile=profile)
            balance = wallet.balance

    return {
        "coin_balance": balance,
    }

def role_flags(request):
    user = getattr(request, "user", None)

    is_authenticated = bool(
        user and user.is_authenticated
    )

    is_superuser = bool(
        is_authenticated and getattr(user, "is_superuser", False)
    )

    profile = None

    if is_authenticated and not is_superuser:
        profile = getattr(user, "profile", None)

    role = getattr(profile, "role", None)

    is_org_admin = role == "organization_admin"
    is_branch_admin = role == "branch_admin"
    is_leader = role == "leader"
    is_member = role == "member"

    is_any_admin = is_superuser or is_org_admin or is_branch_admin
    is_org_or_branch_admin = is_org_admin or is_branch_admin

    return {
        # Base identity
        "nav_profile": profile,
        "nav_role": role,

        # Raw role flags
        "is_superuser": is_superuser,
        "is_org_admin": is_org_admin,
        "is_branch_admin": is_branch_admin,
        "is_leader": is_leader,
        "is_member": is_member,

        # Grouped flags
        "is_any_admin": is_any_admin,
        "is_org_or_branch_admin": is_org_or_branch_admin,

        # Navbar/page permission flags
        "can_see_admin_panel": is_superuser or bool(getattr(user, "is_staff", False)),

        "can_see_task_list": is_superuser or is_org_or_branch_admin,
        "can_see_my_tasks": is_authenticated and not is_superuser,

        "can_see_profiles": is_superuser or is_org_or_branch_admin,
        "can_see_organizations": is_superuser or is_org_admin,
        "can_see_branches": is_superuser or is_org_or_branch_admin,

        "can_see_prizes": is_authenticated,
        "can_see_prize_history": is_authenticated and not is_superuser,
        "can_see_redemptions": is_superuser or is_org_or_branch_admin,

        "can_see_notifications": is_authenticated,
        "can_see_telegram": is_authenticated and not is_superuser,
    }