"""Tâches Celery des transactions (BE-033)."""

from celery import Task, shared_task
from django.conf import settings

from apps.core.sms import SmsPermanentError

from . import services


@shared_task(bind=True, name="apps.trust.tasks.send_visit_code_sms", max_retries=None)
def send_visit_code_sms(self: Task, delivery_id: str, token: str) -> str:
    """Envoie le code de passage ; `token` est chiffré. Mêmes bornes d'essais que l'OTP."""
    redelivered = bool((self.request.delivery_info or {}).get("redelivered"))
    attempt = self.request.retries + 1
    try:
        outcome = services.deliver_visit_code(delivery_id, token, redelivered=redelivered)
    except Exception as exc:
        if isinstance(exc, SmsPermanentError) or attempt >= int(settings.OTP_SMS_MAX_ATTEMPTS):
            services.abandon_visit_code(token, error_type=type(exc).__name__)
            return "failed"
        delay = float(settings.OTP_SMS_RETRY_DELAY) * 2 ** (attempt - 1)
        raise self.retry(countdown=delay) from None
    if outcome == "abandoned":
        services.abandon_visit_code(token, error_type="RedeliveryLimit")
    return outcome


@shared_task(name="apps.trust.tasks.expire_transactions")
def expire_transactions() -> int:
    """Passage périodique (beat) : demandes échues et empreintes à oublier."""
    return services.expire_transactions()
