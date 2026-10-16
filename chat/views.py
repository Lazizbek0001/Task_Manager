from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from chat import services
from chat.models import Message
from documents.api import json_endpoint
from documents.permissions import get_profile
from documents.services.errors import ServiceError
from profiles.models import Profile


def _profile(request):
    profile = get_profile(request.user)
    if profile is None:
        raise ServiceError(_("Your user does not have a profile."), status=403)
    return profile


def _person(p):
    return {
        "id": p.pk,
        "name": p.full_name,
        "organization": p.organization.name if p.organization_id else "",
        "branch": p.branch.name if p.branch_id else "",
        "photo": p.photo.url if p.photo else "",
    }


def _message(m, me):
    local = timezone.localtime(m.created)
    return {
        "id": m.pk,
        "mine": m.author_id == me.pk,
        "author": m.author.full_name if m.author_id else "",
        "body": m.body,
        "file": {"name": m.original_name, "size": m.size, "url": reverse("chat_file", args=[m.pk])} if m.file else None,
        "time": local.strftime("%H:%M"),
        "date": local.strftime("%d.%m.%Y"),
    }


@login_required(login_url="login")
def chat_page(request):
    if get_profile(request.user) is None:
        return render(request, "edo/no_access.html", status=403)
    return render(request, "chat/chat.html", {"open_profile": request.GET.get("with", "")})


@require_GET
@json_endpoint
def conversation_list(request):
    me = _profile(request)
    rows, others = services.conversations_for(me)
    items = []
    for row in rows:
        other = others.get(row.conversation_id)
        last = row.conversation.last_message_at
        items.append({
            "id": row.conversation_id,
            "title": other.full_name if other else row.conversation.title,
            "person": _person(other) if other else None,
            "unread": row.unread,
            "preview": row.last_body or (f"📎 {row.last_file}" if row.last_file else ""),
            "preview_mine": row.last_author == me.pk,
            "time": timezone.localtime(last).strftime("%d.%m %H:%M") if last else "",
        })
    return JsonResponse({"success": True, "conversations": items, "unread_total": services.unread_total(me)})


@require_POST
@json_endpoint
def conversation_direct(request):
    me = _profile(request)
    other = get_object_or_404(Profile, pk=request.POST.get("profile") or 0)
    conversation = services.get_or_create_direct(me, other)
    return JsonResponse({"success": True, "id": conversation.pk, "person": _person(other)})


@json_endpoint
def messages(request, pk):
    me = _profile(request)
    if request.method == "POST":
        message = services.send_message(me, pk, request.POST.get("body", ""), request.FILES.get("file"))
        return JsonResponse({"success": True, "message": _message(message, me)})
    if request.method != "GET":
        raise ServiceError(_("Invalid request."), status=405)
    after = request.GET.get("after")
    before = request.GET.get("before")
    _member, rows = services.messages_page(
        me, pk,
        after=int(after) if after and after.isdigit() else None,
        before=int(before) if before and before.isdigit() else None,
    )
    return JsonResponse({"success": True, "messages": [_message(m, me) for m in rows], "has_more": len(rows) == services.PAGE})


@require_GET
@json_endpoint
def people(request):
    me = _profile(request)
    return JsonResponse({"success": True, "people": [_person(p) for p in services.search_people(me, request.GET.get("q", ""))]})


@require_GET
@json_endpoint
def unread(request):
    return JsonResponse({"success": True, "unread_total": services.unread_total(_profile(request))})


@login_required(login_url="login")
def chat_file(request, message_id):
    me = get_profile(request.user)
    if me is None:
        raise Http404
    message = get_object_or_404(Message, pk=message_id, conversation__members__profile=me)
    if not message.file:
        raise Http404
    response = FileResponse(message.file.open("rb"), as_attachment=True, filename=message.original_name)
    response["X-Content-Type-Options"] = "nosniff"
    return response
