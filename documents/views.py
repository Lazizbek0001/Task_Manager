"""Document pages. Lists and actions talk to documents.api via fetch."""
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
}


@login_required(login_url="login")
def document_list(request, box):
    if box == "registry" and not can_see_registry(request.user):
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
def document_detail(request, pk):
    document = get_object_or_404(
        document_scope(request.user).select_related(
            "doc_type", "correspondent", "branch", "organization", "registered_by", "created_by",
        ),
        pk=pk,
    )
    profile = get_profile(request.user)
    mark_seen(document, profile)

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
