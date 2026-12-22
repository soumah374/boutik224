"""Envoi de SMS journalisé (BE-014).

`send_sms` est le point d'entrée des autres modules : il envoie par le fournisseur composite
(bascule automatique), puis écrit UNE ligne `SmsLog` (succès comme échec) : finalité, fournisseur
retenu, tentatives, statut, empreinte du destinataire. Ni le texte ni le code ni le numéro en clair
ne sont conservés ou journalisés. `send_sms` est synchrone : l'OTP l'appelle depuis une tâche Celery
(`accounts.tasks.send_otp_sms`), jamais depuis la requête HTTP (BE-011-a).
"""

from __future__ import annotations

import logging
from datetime import timedelta

from django.core.exceptions import ImproperlyConfigured
from django.db import DatabaseError, transaction
from django.db.models import F
from django.utils import timezone

from .crypto import blind_index
from .models import SmsLog
from .sms import (
    FINAL_STATUSES,
    SmsAttempt,
    SmsDeliveryError,
    SmsNotConfiguredError,
    SmsSendResult,
    SmsStatus,
    get_sms_provider,
    provider_by_name,
    sms_is_configured,
)

logger = logging.getLogger(__name__)

PENDING_STATUSES = ("queued", "sent", "unknown")
PENDING_MAX_AGE = timedelta(hours=24)


def send_sms(to: str, text: str, *, purpose: str) -> SmsSendResult:
    """Envoie `text` au numéro E.164 `to`. Lève `SmsDeliveryError` (ou une sous-classe)."""
    if not sms_is_configured():
        _write_log(to, purpose, status=SmsStatus.FAILED, attempts=(), error="not_configured")
        raise SmsNotConfiguredError("Aucun fournisseur SMS.", error_type="not_configured")
    provider = get_sms_provider()
    try:
        result = provider.send(to, text, purpose=purpose)
    except SmsDeliveryError as exc:
        _write_log(
            to, purpose, status=SmsStatus.FAILED, attempts=exc.attempts, error=exc.error_type
        )
        raise
    except Exception as exc:
        _write_log(to, purpose, status=SmsStatus.FAILED, attempts=(), error=type(exc).__name__)
        raise
    _write_log(
        to,
        purpose,
        status=result.status,
        attempts=result.attempts,
        provider=result.provider,
        provider_message_id=result.provider_message_id,
    )
    return result


def _write_log(
    to: str,
    purpose: str,
    *,
    status: SmsStatus,
    attempts: tuple[SmsAttempt, ...],
    provider: str = "",
    provider_message_id: str = "",
    error: str = "",
) -> None:
    """Écrit le journal sans jamais faire échouer (ni perdre) un envoi déjà parti."""
    try:
        with transaction.atomic():
            SmsLog.objects.create(
                purpose=purpose,
                provider=provider,
                provider_message_id=provider_message_id,
                status=status.value,
                recipient_hash=blind_index(to),
                recipient_hint=f"**{to[-2:]}",
                attempts=[a.as_dict() for a in attempts],
                error_type=error,
            )
    except DatabaseError:
        logger.error("sms_log_write_failed", extra={"purpose": purpose})


def refresh_sms_status(log: SmsLog) -> SmsStatus:
    """Interroge le fournisseur qui a accepté le message et met à jour le journal.

    Sans effet pour un statut final ou un envoi sans identifiant fournisseur. Une erreur du
    fournisseur laisse le statut inchangé (jamais d'exception).
    """
    current = SmsStatus(log.status)
    if current in FINAL_STATUSES or not log.provider or not log.provider_message_id:
        return current
    try:
        new_status = provider_by_name(log.provider).status(log.provider_message_id)
    except (SmsDeliveryError, ImproperlyConfigured) as exc:
        logger.warning(
            "sms_status_refresh_failed",
            extra={
                "provider": log.provider,
                "error_type": getattr(exc, "error_type", type(exc).__name__),
            },
        )
        return current
    log.status = new_status.value
    log.status_checked_at = timezone.now()
    log.save(update_fields=["status", "status_checked_at", "updated_at"])
    return new_status


def refresh_pending_statuses(limit: int = 100) -> int:
    """Rafraîchit les envois récents non finaux ; renvoie le nombre de lignes mises à jour."""
    pending = (
        SmsLog.objects.filter(
            status__in=PENDING_STATUSES, created_at__gte=timezone.now() - PENDING_MAX_AGE
        )
        .exclude(provider_message_id="")
        .order_by(F("status_checked_at").asc(nulls_first=True), "created_at")[:limit]
    )
    refreshed = 0
    for log in pending:
        before = log.status_checked_at
        refresh_sms_status(log)
        refreshed += log.status_checked_at != before
    return refreshed
