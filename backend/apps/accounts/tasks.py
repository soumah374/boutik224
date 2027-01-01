"""Tâches Celery du module accounts."""

import logging
from collections.abc import Callable

from celery import Task, shared_task
from django.conf import settings

from apps.core.mailer import EmailPermanentError
from apps.core.sms import SmsPermanentError

from . import code_delivery, email_login, email_notices, services, worker_health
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
    redelivered = _redelivered(task)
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


def _redelivered(task: Task) -> bool:
    return bool((task.request.delivery_info or {}).get("redelivered"))


@shared_task(bind=True, name="apps.accounts.tasks.otp_slot")
def otp_slot(self: Task, delivery_id: str, token: str) -> str:
    """Code demandé par `email` ou `both` : durée fixe, envoi à part (voir `email_login`)."""
    return email_login.run_slot(delivery_id, token, redelivered=_redelivered(self)).value


@shared_task(bind=True, name="apps.accounts.tasks.otp_fallback_check")
def otp_fallback_check(self: Task, delivery_id: str, token: str) -> str:
    """Programmé à chaque demande `email` / `both` : SMS si rien n'est parti."""
    return email_login.run_check(delivery_id, token, redelivered=_redelivered(self)).value


@shared_task(name="apps.accounts.tasks.otp_worker_heartbeat")
def otp_worker_heartbeat() -> None:
    worker_health.beat(worker_health.OTP)


@shared_task(name="apps.accounts.tasks.email_worker_heartbeat")
def email_worker_heartbeat() -> None:
    worker_health.beat(worker_health.EMAILS)


def _run_account_code(task: Task, delivery_id: str, token: str) -> str:
    return _run(
        task,
        token,
        lambda redelivered: code_delivery.deliver_account_code(
            delivery_id, token, redelivered=redelivered
        ),
        code_delivery.abandon_account_code,
    )


@shared_task(bind=True, name="apps.accounts.tasks.send_account_code", max_retries=None)
def send_account_code(self: Task, delivery_id: str, token: str) -> str:
    """Envoie par SMS un code du parcours « mon adresse e-mail » (BE-014-a)."""
    return _run_account_code(self, delivery_id, token)


@shared_task(bind=True, name="apps.accounts.tasks.send_account_email", max_retries=None)
def send_account_email(self: Task, delivery_id: str, token: str) -> str:
    """Le même envoi par e-mail, sur la file `emails`."""
    return _run_account_code(self, delivery_id, token)


@shared_task(bind=True, name="apps.accounts.tasks.send_previous_address_notice", max_retries=None)
def send_previous_address_notice(self: Task, notice_id: int) -> None:
    """Avertit l'ancienne adresse. Essais bornés ; ensuite la purge quotidienne l'efface."""
    try:
        email_notices.notify_previous_address(notice_id)
    except Exception as exc:
        attempt = self.request.retries + 1
        if attempt >= int(settings.EVENT_HANDLER_MAX_ATTEMPTS):
            logger.error("email_change_notice_failed", extra={"error_type": type(exc).__name__})
            return
        delay = float(settings.EVENT_HANDLER_BACKOFF_BASE) * 2 ** (attempt - 1)
        countdown = min(delay, float(settings.EVENT_HANDLER_BACKOFF_MAX))
        raise self.retry(countdown=countdown) from None


@shared_task(name="apps.accounts.tasks.purge_previous_email_addresses")
def purge_previous_email_addresses() -> int:
    """Purge quotidienne (beat) des anciennes adresses e-mail de plus de 7 jours."""
    return email_notices.purge_previous_addresses()


@shared_task(name="apps.accounts.tasks.purge_admin_otp_traces")
def purge_admin_otp_traces() -> int:
    """Purge quotidienne (beat) des traces de génération de code trop anciennes."""
    return services.purge_admin_otp_traces()
