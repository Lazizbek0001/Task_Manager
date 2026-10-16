"""JSON endpoints for drafts, approval routes and signing."""
import json

from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from approvals import services
from approvals.signing import get_backend
from documents.api import json_endpoint
from documents.permissions import document_scope
from documents.services.errors import ServiceError


def _json_list(request, name):
    raw = request.POST.get(name) or "[]"
    try:
        value = json.loads(raw)
    except ValueError:
        raise ServiceError(_("Invalid request."))
    if not isinstance(value, list):
        raise ServiceError(_("Invalid request."))
    return value


def _document(request, pk):
    return get_object_or_404(document_scope(request.user), pk=pk)


def _ok(message, **extra):
    return JsonResponse({"success": True, "message": str(message), **extra})


@require_POST
@json_endpoint
def draft_create(request):
    from django.db import transaction

    with transaction.atomic():
        document = services.create_draft(
            request.user, request.POST, files=request.FILES.getlist("files"),
            hashtag_ids=request.POST.getlist("hashtags"),
        )
        steps = _json_list(request, "steps")
        if steps:
            services.set_route(request.user, document, steps, _json_list(request, "deliveries"))
            if request.POST.get("start") == "1":
                services.start_route(request.user, document)
    return _ok(_("Draft saved."), url=reverse("edo_document_detail", args=[document.pk]))


@require_POST
@json_endpoint
def route_set(request, pk):
    services.set_route(request.user, _document(request, pk), _json_list(request, "steps"), _json_list(request, "deliveries"))
    return _ok(_("Route saved."))


@require_POST
@json_endpoint
def route_start(request, pk):
    services.start_route(request.user, _document(request, pk))
    return _ok(_("Sent for approval."))


@require_POST
@json_endpoint
def route_cancel(request, pk):
    services.cancel_route(request.user, _document(request, pk))
    return _ok(_("Approval cancelled."))


@require_POST
@json_endpoint
def decide(request, pk):
    services.decide(request.user, _document(request, pk), request.POST.get("decision"), request.POST.get("comment", ""))
    return _ok(_("Decision saved."))


@require_GET
@json_endpoint
def sign_challenge(request, pk):
    document = _document(request, pk)
    main = document.files.filter(role="main").order_by("-version").first()
    if main is None:
        raise ServiceError(_("Attach at least one file."))
    backend = get_backend()
    step = services._my_pending_step(request.user, document, "sign")
    return JsonResponse({
        "success": True,
        "client": backend.client,
        "is_legal": backend.is_legal,
        "file": main.original_name,
        "challenge": backend.challenge(step, main.sha256),
    })


@require_POST
@json_endpoint
def sign(request, pk):
    services.sign(request, _document(request, pk), request.POST)
    return _ok(_("Document signed."))


@require_POST
@json_endpoint
def refuse_signing(request, pk):
    services.refuse_signing(request.user, _document(request, pk), request.POST.get("comment", ""))
    return _ok(_("Signing refused."))


@require_POST
@json_endpoint
def accept_arrival(request, pk):
    document = services.accept_arrival(request.user, _document(request, pk))
    return _ok(_("Document %(code)s registered.") % {"code": document.reg_code})
