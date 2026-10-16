from django.conf import settings
from django.utils.module_loading import import_string


def get_backend():
    """The signing backend configured in settings.EDO_SIGNATURE_BACKEND."""
    return import_string(settings.EDO_SIGNATURE_BACKEND)()
