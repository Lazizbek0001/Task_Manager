from profiles.models import Profile

def role_management(request):
    ctx = {
        'org': False,
        'branch': False
    }
    if hasattr(request.user, 'profile'):
        if request.user.profile.role == 'organization_admin':
            ctx['org'] = request.user.profile.organization.id
            return ctx, False
        elif request.user.profile.role == 'branch_admin':
            ctx['org'] = request.user.profile.organization.id
            ctx['branch'] = request.user.profile.branch.id
            return ctx, False
        elif request.user.profile.role == 'member':
            return False, False
        
    elif request.user.is_superuser:
        return True, True

    # Users without a profile (or with an unknown role) have no management access.
    return False, False
