"""Who may see and do what with documents.

Superusers (no profile) can read everything; edits need a profile.
Organization admins have every document-flow duty in their organization.
Other duties come from EdoCapability.
"""
from django.db.models import Q

from documents.models import Document, EdoCapability


def get_profile(user):
    if not user.is_authenticated or user.is_superuser:
        return None
    return getattr(user, "profile", None)


def capability(profile):
    if profile is None:
        return EdoCapability()
    try:
        return profile.edo
    except EdoCapability.DoesNotExist:
        return EdoCapability(profile=profile)


def is_org_admin(profile):
    return bool(profile and profile.role == "organization_admin" and profile.organization_id)


def is_branch_admin(profile):
    return bool(profile and profile.role == "branch_admin" and profile.organization_id)


def can_register(user):
    profile = get_profile(user)
    if not profile or not profile.organization_id:
        return False
    return is_org_admin(profile) or is_branch_admin(profile) or capability(profile).is_registrar


def can_see_registry(user):
    """The organization (or branch) document registry."""
    return user.is_superuser or can_register(user)


def document_scope(user):
    """Documents this user may open."""
    docs = Document.objects.all()
    if user.is_superuser:
        return docs
    profile = get_profile(user)
    if not profile:
        return docs.none()

    from approvals.models import ApprovalStep

    reached = ApprovalStep.objects.filter(profile=profile).exclude(status="waiting").values("route__document_id")
    personal = (
        Q(recipients__profile=profile) | Q(created_by=profile) | Q(registered_by=profile)
        | Q(pk__in=reached)  # approvers and signers, once their step is reached
    )
    # Drafts of outgoing/internal documents stay private to their author and route.
    org_wide = Q(organization_id=profile.organization_id) & ~Q(status="draft", direction__in=["outgoing", "internal"])
    if is_org_admin(profile):
        return docs.filter(org_wide | personal).distinct()
    if is_branch_admin(profile) or capability(profile).is_registrar:
        if profile.branch_id:
            org_wide &= Q(branch_id=profile.branch_id) | Q(branch__isnull=True)
        return docs.filter(org_wide | personal).distinct()
    return docs.filter(personal).distinct()


def registry_scope(user):
    """Documents of the user's organization/branch registry (not personal inbox)."""
    docs = Document.objects.exclude(status="draft")
    if user.is_superuser:
        return docs
    profile = get_profile(user)
    if not can_register(user):
        return docs.none()
    docs = docs.filter(organization_id=profile.organization_id)
    if not is_org_admin(profile) and profile.branch_id:
        docs = docs.filter(Q(branch_id=profile.branch_id) | Q(branch__isnull=True))
    return docs


def can_view(user, document):
    return document_scope(user).filter(pk=document.pk).exists()


def can_manage(user, document):
    """Add files, distribute, cancel: registrars/admins of the document's organization, or its creator."""
    profile = get_profile(user)
    if not profile or document.status == "cancelled":
        return False
    if document.created_by_id == profile.id or document.registered_by_id == profile.id:
        return True
    if not can_register(user) or profile.organization_id != document.organization_id:
        return False
    if is_org_admin(profile):
        return True
    return document.branch_id in (None, profile.branch_id)
