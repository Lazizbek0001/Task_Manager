# profiles/views.py
from django.shortcuts import render, redirect
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import JsonResponse
from profiles.models import Profile
from organizations.models import Organization, Branch
from django.contrib import messages
from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import User

def profile_add(request):
    organizations = Organization.objects.filter(is_active=True).order_by("name")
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

        user = User.objects.create(
            username=username,
            password=make_password(password),
            first_name=name,
            last_name=surname,
        )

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

def profile_list(request):
    return render(request, "profiles/profile_list.html")


