"""Tâches Celery du module accounts."""

import logging

from celery import Task, shared_task
from django.conf import settings

from apps.core.sms import SmsPermanentError

from . import services

logger = logging.getLogger(__name__)


def retry_delay(attempt: int) -> float:
    """Attente avant l'essai suivant : `OTP_SMS_RETRY_DELAY * 2^(essai-1)` secondes."""
    return float(settings.OTP_SMS_RETRY_DELAY) * 2 ** (attempt - 1)


@shared_task(bind=True, name="apps.accounts.tasks.send_otp_sms", max_retries=None)
def send_otp_sms(self: Task, delivery_id: str, token: str) -> str:
    """Envoie le SMS d'un code OTP (message publié par `services.request_otp`).

    `token` est chiffré : ni code ni numéro en clair dans le broker ni dans les journaux du
    worker. Essais bornés par `OTP_SMS_MAX_ATTEMPTS` (le premier compris) ; au dernier échec le
    code est supprimé et l'échec signalé. Idempotente (voir `services.deliver_otp_sms`) : requise
    par `CELERY_TASK_REJECT_ON_WORKER_LOST`.
    """
    redelivered = bool((self.request.delivery_info or {}).get("redelivered"))
    attempt = self.request.retries + 1
    try:
        outcome = services.deliver_otp_sms(delivery_id, token, redelivered=redelivered)
    except Exception as exc:
        # Refus définitif : un nouvel essai serait refusé aussi (et coûterait un SMS de plus).
        if isinstance(exc, SmsPermanentError) or attempt >= int(settings.OTP_SMS_MAX_ATTEMPTS):
            services.abandon_otp_sms(token, error_type=type(exc).__name__)
            return "failed"
        logger.warning(
            "otp_sms_retry", extra={"attempt": attempt, "error_type": type(exc).__name__}
        )
        raise self.retry(countdown=retry_delay(attempt)) from None
    if outcome is services.OtpSmsOutcome.ABANDONED:
        services.abandon_otp_sms(token, error_type="RedeliveryLimit")
    elif outcome is services.OtpSmsOutcome.INVALID:
        logger.error("otp_sms_invalid_message")
    return outcome.value


@shared_task(name="apps.accounts.tasks.purge_admin_otp_traces")
def purge_admin_otp_traces() -> int:
    """Purge quotidienne (beat) des traces de génération de code trop anciennes."""
    return services.purge_admin_otp_traces()
