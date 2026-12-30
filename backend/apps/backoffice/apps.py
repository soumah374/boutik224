from django.apps import AppConfig


class BackofficeConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.backoffice"

    def ready(self) -> None:
        from . import events  # noqa: F401  (enregistre les consommateurs)
