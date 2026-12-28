from django.apps import AppConfig


class TrustConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.trust"

    def ready(self) -> None:
        from . import events  # noqa: F401  (enregistre les consommateurs)
