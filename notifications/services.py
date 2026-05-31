import requests

from django.conf import settings
from django.utils import timezone

from notifications.models import Notification, TelegramAccount, TelegramLinkCode


def send_telegram_message(chat_id, text):
    token = getattr(settings, "TELEGRAM_BOT_TOKEN", "")

    if not token:
        raise ValueError("TELEGRAM_BOT_TOKEN is not configured.")

    url = f"https://api.telegram.org/bot{token}/sendMessage"

    response = requests.post(
        url,
        json={
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
        },
        timeout=10,
    )

    response.raise_for_status()
    return response.json()


def create_notification(profile, title, body="", kind="system", url=""):
    notification = Notification.objects.create(
        profile=profile,
        title=title,
        body=body,
        kind=kind,
        url=url,
    )

    telegram_account = getattr(profile, "telegram_account", None)

    if telegram_account and telegram_account.is_linked and telegram_account.telegram_chat_id:
        try:
            text = f"<b>{title}</b>\n\n{body}"

            if url:
                text += f"\n\nOpen: {url}"

            send_telegram_message(
                telegram_account.telegram_chat_id,
                text,
            )

            notification.sent_to_telegram = True
            notification.save(update_fields=["sent_to_telegram"])

        except Exception as error:
            notification.telegram_error = str(error)
            notification.save(update_fields=["telegram_error"])

    return notification


def create_telegram_link_code(profile):
    return TelegramLinkCode.create_for_profile(profile)


def link_telegram_by_code(code, chat_id, telegram_username=""):
    link_code = (
        TelegramLinkCode.objects
        .select_related("profile")
        .filter(
            code=code,
            is_used=False,
            expires_at__gt=timezone.now(),
        )
        .first()
    )

    if not link_code:
        return False, "Invalid or expired code."

    TelegramAccount.objects.update_or_create(
        profile=link_code.profile,
        defaults={
            "telegram_chat_id": str(chat_id),
            "telegram_username": telegram_username or "",
            "is_linked": True,
            "linked_at": timezone.now(),
        },
    )

    link_code.is_used = True
    link_code.save(update_fields=["is_used"])

    create_notification(
        profile=link_code.profile,
        title="Telegram linked",
        body="Your Telegram account was linked successfully.",
        kind="system",
    )

    return True, "Telegram account linked successfully."