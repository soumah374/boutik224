import logging

from django.apps import AppConfig
from django.conf import settings

logger = logging.getLogger(__name__)


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.core"

    def ready(self) -> None:
        from . import celery_signals, crypto, sms
        from .notifications import handlers, tasks  # noqa: F401  (consommateurs et tâches)

        crypto.check_configuration()

        celery_signals.connect()

        # Ici et non dans prod.py : la journalisation n'est configurée qu'après les réglages.
        if settings.SMS_ALLOW_NO_PROVIDER and not sms.sms_is_configured():
            logger.warning(
                "sms_no_provider_configured : aucun SMS ne sera envoyé, "
                "POST /auth/otp/ répond 503. La connexion passe par les codes de l'admin."
            )
