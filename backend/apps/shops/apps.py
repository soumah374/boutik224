from django.apps import AppConfig


class ShopsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.shops"

    def ready(self) -> None:
        from . import qr

        qr.check_configuration()
