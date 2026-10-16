def chat_unread(request):
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated or user.is_superuser:
        return {}
    profile = getattr(user, "profile", None)
    if profile is None:
        return {}
    from chat.services import unread_total

    return {"chat_unread_count": unread_total(profile), "can_see_chat": True}
