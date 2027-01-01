"""Envoi d'un code par le worker, une seule fois par message de la file (SMS et e-mail)."""

from __future__ import annotations

import enum
from collections.abc import Callable

from django.conf import settings

from apps.core.redis_client import get_redis


class DeliveryOutcome(enum.Enum):
    SENT = "sent"
    STALE = "stale"  # code consommé, détruit ou expiré : rien à envoyer
    DUPLICATE = "duplicate"  # déjà envoyé (redélivrance du message)
    ABANDONED = "abandoned"  # redélivrances trop nombreuses
    INVALID = "invalid"  # message illisible : abandon définitif, sans réessai


def deliver_once(
    delivery_id: str,
    *,
    redelivered: bool,
    is_pending: Callable[[], bool],
    send: Callable[[], None],
) -> DeliveryOutcome:
    """Idempotent : un message redélivré par le broker n'envoie pas deux fois (marqueur `done`) et
    les redélivrances sont bornées par `OTP_SMS_MAX_ATTEMPTS`. N'envoie jamais un code qui n'est
    plus utilisable. Lève l'erreur du fournisseur (ou de Redis) pour déclencher un nouvel essai.
    """
    client = get_redis()
    ttl = int(settings.OTP_TTL_SECONDS)
    if client.exists(f"otp:sms:done:{delivery_id}"):
        return DeliveryOutcome.DUPLICATE
    if redelivered:
        counter = f"otp:sms:redelivered:{delivery_id}"
        deliveries = int(client.incr(counter))
        client.expire(counter, ttl)
        if deliveries >= int(settings.OTP_SMS_MAX_ATTEMPTS):
            return DeliveryOutcome.ABANDONED
    if not is_pending():
        return DeliveryOutcome.STALE
    send()
    client.set(f"otp:sms:done:{delivery_id}", 1, ex=ttl)
    return DeliveryOutcome.SENT
