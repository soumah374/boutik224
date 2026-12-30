from django.apps import AppConfig


class ListingsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.listings"

    def ready(self) -> None:
        from apps.core.backlog_metrics import register_backlog

        from . import events  # noqa: F401  (enregistre les consommateurs d'événements)
        from .cleanup_services import account_purge_backlog

        register_backlog("account_media", account_purge_backlog)
