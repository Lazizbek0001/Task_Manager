from django.utils.translation import gettext as _
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages

from organizations.models import Organization, Branch

@login_required(login_url='login')
def organization_list(request):
    if not request.user.is_superuser:
        return redirect('home')
    organizations = Organization.objects.all().order_by("name")

    context = {
        "organizations": organizations,
    }

    return render(request, "organizations/organization_list.html", context)


@login_required(login_url='login')
def organization_create(request):
    if not request.user.is_superuser:
        return redirect('home')
    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        description = request.POST.get("description", "").strip()
        is_active = request.POST.get("is_active") == "on"

        if not name:
            messages.error(request, _("Organization name is required."))
            return redirect("organization_create")

        if Organization.objects.filter(name__iexact=name).exists():
            messages.error(request, _("Organization with this name already exists."))
            return redirect("organization_create")

        Organization.objects.create(
            name=name,
            description=description,
            is_active=is_active,
        )

        messages.success(request, _("Organization created successfully."))
        return redirect("organization_list")

    return render(request, "organizations/organization_form.html", {
        "page_title": "Create Organization",
        "submit_text": "Create Organization",
        "organization": None,
    })


@login_required(login_url='login')
def organization_edit(request, pk):
    if not request.user.is_superuser:
        return redirect('home')
    organization = get_object_or_404(Organization, pk=pk)

    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        description = request.POST.get("description", "").strip()
        is_active = request.POST.get("is_active") == "on"

        if not name:
            messages.error(request, _("Organization name is required."))
            return redirect("organization_edit", pk=organization.pk)

        if Organization.objects.filter(name__iexact=name).exclude(pk=organization.pk).exists():
            messages.error(request, _("Another organization with this name already exists."))
            return redirect("organization_edit", pk=organization.pk)

        organization.name = name
        organization.description = description
        organization.is_active = is_active
        organization.save(update_fields=["name", "description", "is_active", "updated"])

        messages.success(request, _("Organization updated successfully."))
        return redirect("organization_list")

    return render(request, "organizations/organization_form.html", {
        "page_title": "Edit Organization",
        "submit_text": "Save Changes",
        "organization": organization,
    })


@login_required(login_url='login')
def organization_delete(request, pk):
    if not request.user.is_superuser:
        return redirect('home')
    organization = get_object_or_404(Organization, pk=pk)

    if request.method == "POST":
        organization.delete()
        messages.success(request, _("Organization deleted successfully."))
        return redirect("organization_list")

    messages.error(request, _("Invalid delete request."))
    return redirect("organization_list")


@login_required(login_url='login')
def branch_list(request):
    organizations = Organization.objects.filter(is_active=True).order_by("name")

    return render(request, "branches/branch_list.html", {
        "organizations": organizations,
    })


@login_required(login_url='login')
def branch_create(request):
    organizations = Organization.objects.filter(is_active=True).order_by("name")

    if request.method == "POST":
        organization_id = request.POST.get("organization")
        name = request.POST.get("name", "").strip()
        address = request.POST.get("address", "").strip()
        is_active = request.POST.get("is_active") == "on"

        organization = Organization.objects.filter(id=organization_id).first()

        if not organization:
            messages.error(request, _("Organization is required."))
            return redirect("branch_create")

        if not name:
            messages.error(request, _("Branch name is required."))
            return redirect("branch_create")

        if Branch.objects.filter(organization=organization, name__iexact=name).exists():
            messages.error(request, _("This branch already exists in selected organization."))
            return redirect("branch_create")

        Branch.objects.create(
            organization=organization,
            name=name,
            address=address,
            is_active=is_active,
        )

        messages.success(request, _("Branch created successfully."))
        return redirect("branch_list")

    return render(request, "branches/branch_form.html", {
        "page_title": "Create Branch",
        "submit_text": "Create Branch",
        "branch": None,
        "organizations": organizations,
    })


@login_required
def branch_edit(request, pk):
    branch = get_object_or_404(Branch.objects.select_related("organization"), pk=pk)
    organizations = Organization.objects.filter(is_active=True).order_by("name")

    if request.method == "POST":
        organization_id = request.POST.get("organization")
        name = request.POST.get("name", "").strip()
        address = request.POST.get("address", "").strip()
        is_active = request.POST.get("is_active") == "on"

        organization = Organization.objects.filter(id=organization_id).first()

        if not organization:
            messages.error(request, _("Organization is required."))
            return redirect("branch_edit", pk=branch.pk)

        if not name:
            messages.error(request, _("Branch name is required."))
            return redirect("branch_edit", pk=branch.pk)

        if (
            Branch.objects
            .filter(organization=organization, name__iexact=name)
            .exclude(pk=branch.pk)
            .exists()
        ):
            messages.error(request, _("Another branch with this name already exists in selected organization."))
            return redirect("branch_edit", pk=branch.pk)

        branch.organization = organization
        branch.name = name
        branch.address = address
        branch.is_active = is_active
        branch.save(update_fields=["organization", "name", "address", "is_active", "updated"])

        messages.success(request, _("Branch updated successfully."))
        return redirect("branch_list")

    return render(request, "branches/branch_form.html", {
        "page_title": "Edit Branch",
        "submit_text": "Save Changes",
        "branch": branch,
        "organizations": organizations,
    })


@login_required
def branch_delete(request, pk):
    branch = get_object_or_404(Branch, pk=pk)

    if request.method == "POST":
        branch.delete()
        messages.success(request, _("Branch deleted successfully."))
        return redirect("branch_list")

    messages.error(request, _("Invalid delete request."))
    return redirect("branch_list")