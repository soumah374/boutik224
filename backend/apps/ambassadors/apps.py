from django.apps import AppConfig


class AmbassadorsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.ambassadors"

    def ready(self) -> None:
        from . import events  # noqa: F401  (enregistre les consommateurs d'événements)
