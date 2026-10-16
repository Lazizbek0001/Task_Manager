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
    pending_approvals = pending_signing = awaiting = 0
    if profile:
        from approvals.models import ApprovalStep
        from documents.models import Document

        steps = ApprovalStep.objects.filter(profile=profile, status="pending")
        pending_approvals = steps.filter(kind="approve").count()
        pending_signing = steps.filter(kind="sign").count()
        if can_register(user):
            awaiting = Document.objects.filter(
                organization_id=profile.organization_id, direction="incoming", status="draft",
                source_document__isnull=False,
            ).count()
    return {
        "can_see_edo": True,
        "edo_pending_approvals": pending_approvals,
        "edo_pending_signing": pending_signing,
        "edo_awaiting_count": awaiting,
        "can_register_documents": can_register(user),
        "can_see_document_registry": can_see_registry(user),
        "edo_unseen_count": unseen,
        "can_see_edo_control": bool(profile) and (
            is_org_admin(profile) or is_branch_admin(profile)
            or capability(profile).is_head or capability(profile).is_controller
        ),
    }
