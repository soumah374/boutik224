"""Signe de vie des workers des codes et des e-mails (BE-014-a).

beat publie toutes les 30 s une tâche sur chacune des deux files ; un worker arrêté, ou en retard
de plus de 90 s, cesse d'être vu et l'e-mail n'est plus annoncé. État de la plateforme seulement :
rien ne dépend d'un numéro.
"""

from __future__ import annotations

import logging

import redis

from apps.core.redis_client import get_redis

logger = logging.getLogger(__name__)

OTP, EMAILS = "otp", "emails"
ALIVE_SECONDS = 90


def key(queue: str) -> str:
    return f"worker:alive:{queue}"


def beat(queue: str) -> None:
    get_redis().set(key(queue), 1, ex=ALIVE_SECONDS)


def email_ready() -> bool:
    try:
        return get_redis().exists(key(OTP), key(EMAILS)) == 2
    except redis.RedisError:
        logger.error("worker_health_unavailable")
        return False
