"""Document pages. Lists and actions talk to documents.api via fetch."""
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from documents.models import DELIVERY_CHOICES, DIRECTION_CHOICES, Document, DocumentFile
from documents.permissions import can_manage, can_register, can_see_registry, document_scope, get_profile
from documents.services.distribution import mark_seen

BOX_TITLES = {
    "incoming": gettext_lazy("Incoming documents"),
    "my": gettext_lazy("My documents"),
    "registry": gettext_lazy("Document registry"),
    "control": gettext_lazy("Under my control"),
    "approvals": gettext_lazy("For approval"),
    "signing": gettext_lazy("For signing"),
    "outgoing": gettext_lazy("Outgoing documents"),
    "awaiting": gettext_lazy("Awaiting registration"),
    "appeals": gettext_lazy("Citizen appeals"),
}


@login_required(login_url="login")
def document_list(request, box):
    if box in ("registry", "awaiting") and not can_see_registry(request.user):
        return render(request, "edo/no_access.html", status=403)
    return render(request, "edo/document_list.html", {
        "box": box,
        "box_title": BOX_TITLES[box],
        "can_register": can_register(request.user),
    })


@login_required(login_url="login")
def document_new(request):
    if not can_register(request.user):
        return render(request, "edo/no_access.html", status=403)
    return render(request, "edo/document_form.html", {
        "directions": [d for d in DIRECTION_CHOICES if d[0] in ("incoming", "internal")],
        "delivery_methods": DELIVERY_CHOICES,
    })


@login_required(login_url="login")
def appeal_new(request):
    from documents.models import AppealDetails

    if not can_register(request.user):
        return render(request, "edo/no_access.html", status=403)
    return render(request, "edo/appeal_form.html", {
        "appeal_types": AppealDetails.TYPE_CHOICES,
        "channels": AppealDetails.CHANNEL_CHOICES,
        "due_days": settings.EDO_APPEAL_DUE_DAYS,
    })


@login_required(login_url="login")
def draft_new(request):
    if get_profile(request.user) is None:
        return render(request, "edo/no_access.html", status=403)
    return render(request, "edo/draft_form.html", {
        "directions": [d for d in DIRECTION_CHOICES if d[0] in ("outgoing", "internal")],
    })


def _route_context(request, document):
    """Approval route data for the document card (empty when there is no route)."""
    from approvals.models import ApprovalRoute
    from approvals.services import can_sign_documents, is_author
    from approvals.signing import get_backend

    try:
        route = document.approval_route
    except ApprovalRoute.DoesNotExist:
        return {"route": None}
    profile = get_profile(request.user)
    steps = list(route.steps.select_related("profile", "profile__branch").prefetch_related("signature"))
    mine = next((s for s in steps if profile and s.profile_id == profile.id and s.status == "pending"), None)
    author = is_author(request.user, document)
    return {
        "route": route,
        "route_steps": steps,
        "my_step": mine,
        "is_author": author,
        "can_edit_route": author and document.status == "draft",
        "can_cancel_route": author and document.status in ("on_approval", "on_signing"),
        "planned_deliveries": document.planned_deliveries.select_related("profile"),
        "signing_backend": get_backend(),
    }


@login_required(login_url="login")
def document_detail(request, pk):
    document = get_object_or_404(
        document_scope(request.user).select_related(
            "doc_type", "correspondent", "branch", "organization", "registered_by", "created_by",
        ),
        pk=pk,
    )
    profile = get_profile(request.user)
    mark_seen(document, profile)

    appeal = getattr(document, "appeal", None) if document.direction == "appeal" else None
    if appeal is not None:
        from documents.services.appeals import log_personal_data_view

        log_personal_data_view(request.user, document)

    my_rows = list(document.recipients.filter(profile=profile)) if profile else []

    from documents.services.resolutions import can_control, can_write_resolution

    resolutions = list(
        document.resolutions.select_related("author", "responsible", "controller", "task", "parent")
        .prefetch_related("co_executors")
    )
    for resolution in resolutions:
        resolution.user_can_control = can_control(request.user, resolution)
        resolution.user_can_delegate = can_write_resolution(request.user, document, parent=resolution)
        resolution.is_overdue = bool(
            resolution.status in ("active", "rework") and resolution.end_date
            and resolution.end_date < timezone.localdate()
        )
    return render(request, "edo/document_detail.html", {
        "document": document,
        "files": document.files.select_related("uploaded_by"),
        "recipients": document.recipients.select_related("profile", "profile__branch", "sent_by"),
        "events": document.events.select_related("actor")[:200],
        "hashtags": document.hashtags.all(),
        "can_manage": can_manage(request.user, document),
        "my_rows": my_rows,
        "can_acknowledge": any(r.acknowledged_at is None for r in my_rows),
        "resolutions": resolutions,
        "can_write_resolution": can_write_resolution(request.user, document),
        "can_accept_arrival": (
            document.direction == "incoming" and document.status == "draft" and bool(document.source_document_id)
            and can_register(request.user) and profile is not None
            and profile.organization_id == document.organization_id
        ),
        "appeal": appeal,
        **_route_context(request, document),
    })


@login_required(login_url="login")
def document_file_download(request, pk, file_id):
    document = get_object_or_404(document_scope(request.user), pk=pk)
    stored = get_object_or_404(DocumentFile, pk=file_id, document=document)
    try:
        handle = stored.file.open("rb")
    except FileNotFoundError:
        raise Http404(_("File not found."))
    inline = request.GET.get("inline") == "1" and stored.original_name.lower().endswith((".pdf", ".png", ".jpg", ".jpeg"))
    response = FileResponse(handle, as_attachment=not inline, filename=stored.original_name)
    response["X-Content-Type-Options"] = "nosniff"
    return response
