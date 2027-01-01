"""Tâches Celery du module accounts."""

import logging
from collections.abc import Callable

from celery import Task, shared_task
from django.conf import settings

from apps.core.mailer import EmailPermanentError
from apps.core.sms import SmsPermanentError

from . import code_delivery, email_login, services
from .delivery import DeliveryOutcome

logger = logging.getLogger(__name__)


def retry_delay(attempt: int) -> float:
    """Attente avant l'essai suivant : `OTP_SMS_RETRY_DELAY * 2^(essai-1)` secondes."""
    return float(settings.OTP_SMS_RETRY_DELAY) * 2 ** (attempt - 1)


def _run(
    task: Task,
    token: str,
    deliver: Callable[[bool], DeliveryOutcome],
    abandon: Callable[..., None],
) -> str:
    """Essais bornés par `OTP_SMS_MAX_ATTEMPTS` (le premier compris) ; au dernier échec,
    `abandon`. Un refus définitif n'est pas réessayé : il serait refusé aussi (et coûterait un
    envoi de plus)."""
    redelivered = bool((task.request.delivery_info or {}).get("redelivered"))
    attempt = task.request.retries + 1
    try:
        outcome = deliver(redelivered)
    except Exception as exc:
        permanent = isinstance(exc, SmsPermanentError | EmailPermanentError)
        if permanent or attempt >= int(settings.OTP_SMS_MAX_ATTEMPTS):
            abandon(token, error_type=type(exc).__name__)
            return "failed"
        logger.warning(
            "otp_sms_retry", extra={"attempt": attempt, "error_type": type(exc).__name__}
        )
        raise task.retry(countdown=retry_delay(attempt)) from None
    if outcome is DeliveryOutcome.ABANDONED:
        abandon(token, error_type="RedeliveryLimit")
    elif outcome is DeliveryOutcome.INVALID:
        logger.error("otp_sms_invalid_message")
    return outcome.value


@shared_task(bind=True, name="apps.accounts.tasks.send_otp_sms", max_retries=None)
def send_otp_sms(self: Task, delivery_id: str, token: str) -> str:
    """Envoie le SMS d'un code OTP (message publié par `services.request_otp`).

    `token` est chiffré : ni code ni numéro en clair dans le broker ni dans les journaux du
    worker. Idempotente (voir `delivery.deliver_once`) : requise par
    `CELERY_TASK_REJECT_ON_WORKER_LOST`.
    """
    return _run(
        self,
        token,
        lambda redelivered: services.deliver_otp_sms(delivery_id, token, redelivered=redelivered),
        services.abandon_otp_sms,
    )


@shared_task(bind=True, name="apps.accounts.tasks.dispatch_otp", max_retries=None)
def dispatch_otp(self: Task, delivery_id: str, token: str) -> str:
    """Choisit SMS ou e-mail pour un code demandé par `email` ou `both` (BE-014-a)."""
    return _run(
        self,
        token,
        lambda redelivered: email_login.dispatch(delivery_id, token, redelivered=redelivered),
        services.abandon_otp_sms,
    )


@shared_task(bind=True, name="apps.accounts.tasks.send_otp_email", max_retries=None)
def send_otp_email(self: Task, delivery_id: str, token: str) -> str:
    """Envoie par e-mail un code de connexion (publié par `dispatch_otp`)."""
    return _run(
        self,
        token,
        lambda redelivered: email_login.deliver_otp_email(
            delivery_id, token, redelivered=redelivered
        ),
        email_login.abandon_otp_email,
    )


@shared_task(bind=True, name="apps.accounts.tasks.send_account_code", max_retries=None)
def send_account_code(self: Task, delivery_id: str, token: str) -> str:
    """Envoie un code du parcours « mon adresse e-mail » (BE-014-a), comme `send_otp_sms`."""
    return _run(
        self,
        token,
        lambda redelivered: code_delivery.deliver_account_code(
            delivery_id, token, redelivered=redelivered
        ),
        code_delivery.abandon_account_code,
    )


@shared_task(name="apps.accounts.tasks.purge_admin_otp_traces")
def purge_admin_otp_traces() -> int:
    """Purge quotidienne (beat) des traces de génération de code trop anciennes."""
    return services.purge_admin_otp_traces()
