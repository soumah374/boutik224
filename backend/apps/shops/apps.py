from django.apps import AppConfig


class ShopsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.shops"

    def ready(self) -> None:
        from . import events, qr  # noqa: F401  (enregistre les consommateurs d'événements)

        qr.check_configuration()
