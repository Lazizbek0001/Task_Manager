from documents.permissions import (
    can_register, can_see_registry, capability, get_profile, is_branch_admin, is_org_admin,
)


def edo_flags(request):
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return {}

    from documents.models import DocumentRecipient

    profile = get_profile(user)
    unseen = 0
    if profile:
        unseen = (
            DocumentRecipient.objects.filter(profile=profile, first_seen_at__isnull=True)
            .exclude(document__status__in=["draft", "cancelled"])
            .count()
        )
    return {
        "can_see_edo": True,
        "can_register_documents": can_register(user),
        "can_see_document_registry": can_see_registry(user),
        "edo_unseen_count": unseen,
        "can_see_edo_control": bool(profile) and (
            is_org_admin(profile) or is_branch_admin(profile)
            or capability(profile).is_head or capability(profile).is_controller
        ),
    }
