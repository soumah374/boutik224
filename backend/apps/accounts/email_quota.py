"""Quotas propres à l'e-mail (BE-014-a), pour ne pas pouvoir inonder la boîte d'un tiers.

Appliqués par le worker, au moment d'envoyer, et en SILENCE : un refus visible dirait qu'une
adresse est liée à un compte ou qu'on vient de lui écrire. Seuls les messages réellement envoyés
comptent. Redis indisponible : l'erreur est propagée, rien ne part (échec fermé).

  email:quota:ip:<ip>            envois demandés depuis une adresse IP, par heure
  email:quota:address:<adresse>  envois vers une boîte, par jour
  email:quota:global             tous les envois, par jour
"""

from __future__ import annotations

import logging

from django.conf import settings

from apps.core.crypto import blind_index
from apps.core.rate_limit import hit, refund
from apps.core.redis_client import get_redis

from . import metrics
from .email_address import email_lookup_key

logger = logging.getLogger(__name__)

HOUR_SECONDS = 3600
DAY_SECONDS = 86_400


def allow(email: str, ip_hash: str, delivery_id: str) -> bool:
    """Réserve un envoi ; vrai sans rien recompter pour un nouvel essai du même message."""
    marker = f"email:allowed:{delivery_id}"
    if get_redis().exists(marker):
        return True
    quotas = (
        (
            f"email:quota:ip:{ip_hash}",
            int(settings.EMAIL_IP_HOURLY_LIMIT),
            HOUR_SECONDS,
            "email_ip",
        ),
        (
            f"email:quota:address:{blind_index(email_lookup_key(email))}",
            int(settings.EMAIL_ADDRESS_DAILY_LIMIT),
            DAY_SECONDS,
            "email_address",
        ),
        ("email:quota:global", int(settings.EMAIL_GLOBAL_DAILY_LIMIT), DAY_SECONDS, "email_global"),
    )
    passed: list[tuple[str, int]] = []
    for key, limit, window, scope in quotas:
        result = hit(key, limit=limit, window_seconds=window)
        if not result.allowed:
            metrics.QUOTA_REACHED.labels(scope=scope).inc()
            logger.warning("quota_reached", extra={"scope": scope})
            for earlier, earlier_window in (*passed, (key, window)):
                refund(earlier, window_seconds=earlier_window)
            return False
        passed.append((key, window))
    get_redis().set(marker, 1, ex=int(settings.OTP_TTL_SECONDS))
    return True
