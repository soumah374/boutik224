from django.apps import AppConfig


class PaymentsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.payments"

    def ready(self) -> None:
        from apps.referentials import write_services

        from . import events  # noqa: F401  (enregistre les consommateurs d'événements)
        from .boosts import guard_commune_deactivation

        write_services.register_deactivation_guard("commune", guard_commune_deactivation)
