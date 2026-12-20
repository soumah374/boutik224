from django.apps import AppConfig


class ReferentialsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.referentials"
    label = "referentials"

    def ready(self) -> None:
        from . import signals  # noqa: F401
