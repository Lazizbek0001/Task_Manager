from django.shortcuts import render
from django.http import JsonResponse
from django.urls import reverse
from organizations.models import Branch
from profiles.models import Profile
from django.core.paginator import Paginator
from django.db.models import Q

def branches_json(request):
    organization_id = request.GET.get("organization_id")

    branches = (
        Branch.objects
        .filter(is_active=True)
        .select_related("organization")
        .order_by("organization__name", "name")
    )

    if organization_id:
        branches = branches.filter(organization_id=organization_id)

    data = [
        {
            "id": branch.id,
            "name": branch.name,
            "address": branch.address or "-",
            "organization_id": branch.organization_id,
            "organization": branch.organization.name,
            "is_active": branch.is_active,
            "created": branch.created.strftime("%Y-%m-%d %H:%M"),
            "edit_url": reverse("branch_edit", args=[branch.id]),
            "delete_url": reverse("branch_delete", args=[branch.id]),
        }
        for branch in branches
    ]

    return JsonResponse({"branches": data})



def profile_list_json(request):
    search = request.GET.get("search", "").strip()
    role = request.GET.get("role", "").strip()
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
        .order_by("-created")
    )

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
            "organization": profile.organization.name if getattr(profile, "organization", None) else "-",
            "branch": profile.branch.name if getattr(profile, "branch", None) else "-",
            "created": profile.created.strftime("%Y-%m-%d %H:%M"),
            "photo": profile.photo.url if profile.photo else None,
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