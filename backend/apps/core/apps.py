from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.core"

    def ready(self) -> None:
        from . import celery_signals, crypto

        crypto.check_configuration()

        celery_signals.connect()
