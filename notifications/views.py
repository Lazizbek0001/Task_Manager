from django.utils.translation import gettext as _
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.shortcuts import render, redirect
from django.urls import reverse

from home.views import get_request_profile
from notifications.models import Notification
from notifications.services import create_telegram_link_code


@login_required
def notification_list(request):
    profile = get_request_profile(request)

    if not profile:
        messages.error(request, _("Your user does not have a profile."))
        return redirect("dashboard")

    return render(request, "notifications/notification_list.html")


@login_required
def notification_list_json(request):
    profile = get_request_profile(request)

    if not profile:
        return JsonResponse({
            "success": False,
            "message": _("Your user does not have a profile."),
        }, status=403)

    status = request.GET.get("status", "").strip()
    page_number = request.GET.get("page", 1)
    per_page = request.GET.get("per_page", 10)

    try:
        per_page = int(per_page)
    except ValueError:
        per_page = 10

    if per_page not in [5, 10, 20, 50]:
        per_page = 10

    notifications = Notification.objects.filter(profile=profile).order_by("-created")

    if status == "unread":
        notifications = notifications.filter(is_read=False)

    if status == "read":
        notifications = notifications.filter(is_read=True)

    paginator = Paginator(notifications, per_page)
    page_obj = paginator.get_page(page_number)

    data = []

    for item in page_obj.object_list:
        data.append({
            "id": item.id,
            "title": item.title,
            "body": item.body,
            "kind": item.kind,
            "kind_display": item.get_kind_display(),
            "url": item.url,
            "is_read": item.is_read,
            "created": item.created.strftime("%Y-%m-%d %H:%M"),
            "mark_read_url": reverse("notification_mark_read", args=[item.id]),
        })

    return JsonResponse({
        "success": True,
        "notifications": data,
        "unread_count": Notification.objects.filter(profile=profile, is_read=False).count(),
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


@login_required
def notification_mark_read(request, pk):
    profile = get_request_profile(request)

    if not profile:
        return JsonResponse({
            "success": False,
            "message": _("Your user does not have a profile."),
        }, status=403)

    if request.method != "POST":
        return JsonResponse({
            "success": False,
            "message": _("Invalid request."),
        }, status=400)

    notification = Notification.objects.filter(
        id=pk,
        profile=profile,
    ).first()

    if not notification:
        return JsonResponse({
            "success": False,
            "message": _("Notification not found."),
        }, status=404)

    notification.is_read = True
    notification.save(update_fields=["is_read"])

    return JsonResponse({
        "success": True,
        "message": _("Notification marked as read."),
    })


@login_required
def telegram_link_page(request):
    profile = get_request_profile(request)

    if not profile:
        messages.error(request, _("Your user does not have a profile."))
        return redirect("dashboard")

    telegram_account = getattr(profile, "telegram_account", None)

    return render(request, "notifications/telegram_link.html", {
        "telegram_account": telegram_account,
    })


@login_required
def telegram_generate_code(request):
    profile = get_request_profile(request)

    if not profile:
        return JsonResponse({
            "success": False,
            "message": _("Your user does not have a profile."),
        }, status=403)

    if request.method != "POST":
        return JsonResponse({
            "success": False,
            "message": _("Invalid request."),
        }, status=400)

    link_code = create_telegram_link_code(profile)

    return JsonResponse({
        "success": True,
        "code": link_code.code,
        "expires_at": link_code.expires_at.strftime("%Y-%m-%d %H:%M"),
        "message": _("Telegram link code generated."),
    })