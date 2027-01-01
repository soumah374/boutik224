from django.apps import AppConfig


class AccountsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.accounts"

    def ready(self) -> None:
        from . import events, otp, services, tokens  # noqa: F401  (events : consommateurs)

        otp.check_configuration()
        tokens.check_configuration()
        services.check_admin_otp_configuration()
        services.check_refresh_grace_configuration()
