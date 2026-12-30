"""Limitation de débit par défaut de l'API (BE-003-a).

Fenêtre fixe d'une minute sur Redis (`apps.core.rate_limit.hit`, atomique, partagée entre les
workers). Deux compteurs distincts :
- anonyme : par IP cliente (`get_client_ip`, qui respecte `TRUSTED_PROXY_COUNT` ; IPv6 groupée
  par /64) ;
- authentifié : par compte, quelle que soit l'IP (un mobile change d'adresse en roaming).
Taux réglés par `API_THROTTLE_ANON_PER_MINUTE` et `API_THROTTLE_USER_PER_MINUTE`.

Le dépassement lève `RateLimitedError` (429, `rate_limited`, `Retry-After`, format commun).
Si Redis est indisponible la requête passe (fail-open) : la limite par défaut est une protection
de confort, elle ne doit pas transformer une panne Redis en panne totale de l'API. Les quotas
sensibles (OTP, vérification, refresh, liens courts) ont leurs propres règles dans leurs services.
Les vues qui gèrent leur quota déclarent `throttle_classes = []`.
"""

from __future__ import annotations

import logging
from typing import Any

import redis
from django.conf import settings
from rest_framework.request import Request
from rest_framework.throttling import BaseThrottle

from .client_ip import get_client_ip, ip_bucket
from .crypto import blind_index
from .rate_limit import hit

logger = logging.getLogger(__name__)

WINDOW_SECONDS = 60


class DefaultRateThrottle(BaseThrottle):
    scope = ""  # une sous-classe nommée a son propre compteur

    def _subject(self, request: Request) -> tuple[str, int]:
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            return f"user:{user.pk}", int(settings.API_THROTTLE_USER_PER_MINUTE)
        return f"anon:{ip_bucket(get_client_ip(request))}", int(
            settings.API_THROTTLE_ANON_PER_MINUTE
        )

    def _key(self, subject: str) -> str:
        if not self.scope:
            return f"throttle:{subject}"
        return f"throttle:{self.scope}:{blind_index(subject)}"

    def allow_request(self, request: Request, view: Any) -> bool:
        subject, limit = self._subject(request)
        try:
            result = hit(self._key(subject), limit=limit, window_seconds=WINDOW_SECONDS)
        except redis.RedisError:
            logger.warning("limitation de débit ignorée : Redis indisponible")
            return True
        if not result.allowed:
            # Import différé : `exceptions` importe DRF, qui charge cette classe (cycle).
            from .exceptions import RateLimitedError

            raise RateLimitedError(retry_after=result.retry_after)
        return True
