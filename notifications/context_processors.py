from notifications.models import Notification


def notification_count(request):
    count = 0

    if request.user.is_authenticated and not request.user.is_superuser:
        profile = getattr(request.user, "profile", None)

        if profile:
            count = Notification.objects.filter(
                profile=profile,
                is_read=False,
            ).count()

    return {
        "notification_unread_count": count,
    }