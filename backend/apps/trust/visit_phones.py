"""Numéro d'un client sans compte, gardé le temps de lui envoyer son solde (BE-043).

Dans Redis seulement, chiffré, 25 h au plus après la demande de code. Sans Redis, rien n'est gardé
et le solde n'est pas envoyé : le passage, lui, n'est jamais bloqué.
"""

import logging
from collections.abc import Sequence

import redis
from django.views.decorators.debug import sensitive_variables

from apps.core.crypto import DecryptionError, decrypt, encrypt
from apps.core.redis_client import get_redis

logger = logging.getLogger(__name__)

TTL_SECONDS = 25 * 3600


def _key(transaction_id: int) -> str:
    return f"trust:visit:phone:{transaction_id}"


def _unavailable() -> None:
    logger.error("visit_phone_store_unavailable")


@sensitive_variables("phone")
def remember(transaction_id: int, phone: str) -> None:
    try:
        get_redis().set(_key(transaction_id), encrypt(phone), ex=TTL_SECONDS)
    except redis.RedisError:
        _unavailable()


@sensitive_variables("token")
def take(transaction_id: int) -> str | None:
    """Lit et efface en une opération."""
    try:
        pipe = get_redis().pipeline(transaction=True)
        pipe.get(_key(transaction_id))
        pipe.delete(_key(transaction_id))
        token, _ = pipe.execute()
    except redis.RedisError:
        _unavailable()
        return None
    if token is None:
        return None
    try:
        return decrypt(token)
    except DecryptionError:
        logger.error("visit_phone_unreadable")
        return None


def forget(transaction_ids: Sequence[int]) -> None:
    if not transaction_ids:
        return
    try:
        get_redis().delete(*(_key(pk) for pk in transaction_ids))
    except redis.RedisError:
        _unavailable()  # effacé au plus tard à l'échéance
