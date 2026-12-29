from django.apps import AppConfig


class LoyaltyConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.loyalty"

    def ready(self) -> None:
        from . import events  # noqa: F401  (enregistre les consommateurs d'événements)
