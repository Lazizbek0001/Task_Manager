"""Login by OneID identity (PINFL) mapped to Profile.pin.

The real OneID flow (OAuth2 authorization code → identity with PINFL) plugs
into the same backend; until then only the DEBUG stub can call it.
"""
from django.conf import settings
from django.contrib.auth.backends import BaseBackend
from django.contrib.auth import get_user_model

from profiles.models import Profile


def oneid_enabled():
    return bool(getattr(settings, "ONEID_ENABLED", False))


def stub_enabled():
    """The PINFL-only stub is a login bypass: development only."""
    return oneid_enabled() and settings.DEBUG


class OneIDBackend(BaseBackend):
    def authenticate(self, request, oneid_pin=None, **kwargs):
        if oneid_pin is None or not oneid_enabled():
            return None
        digits = "".join(ch for ch in str(oneid_pin) if ch.isdigit())
        if len(digits) != 14:
            return None
        profile = Profile.objects.select_related("user").filter(pin=int(digits)).first()
        if profile is None or not profile.user.is_active or profile.user.is_superuser:
            return None
        return profile.user

    def get_user(self, user_id):
        return get_user_model().objects.filter(pk=user_id, is_active=True).first()
