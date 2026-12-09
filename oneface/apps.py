from django.apps import AppConfig


class OnefaceConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "oneface"
    verbose_name = "one-face SSO"

    def ready(self):
        from . import signals  # noqa: F401
