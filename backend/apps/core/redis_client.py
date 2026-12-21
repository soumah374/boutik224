"""Accès Redis (quotas, codes OTP) : client unique, fabrique sélectionnée par réglage.

`settings.REDIS_CLIENT_FACTORY` désigne un callable sans argument renvoyant un client
`redis.Redis` avec `decode_responses=True`. En test, la fabrique renvoie un faux Redis en
mémoire (fakeredis) : aucun service externe réel. Même principe que `OUTBOX_PUBLISHER`.
"""

from __future__ import annotations

from functools import lru_cache

import redis
from django.conf import settings
from django.utils.module_loading import import_string

SOCKET_TIMEOUT_SECONDS = 2.0


@lru_cache(maxsize=4)
def _client_for(url: str) -> redis.Redis:
    return redis.Redis.from_url(
        url,
        decode_responses=True,
        socket_connect_timeout=SOCKET_TIMEOUT_SECONDS,
        socket_timeout=SOCKET_TIMEOUT_SECONDS,
        health_check_interval=30,
    )


def default_factory() -> redis.Redis:
    """Client partagé (pool de connexions) sur `settings.REDIS_URL`."""
    return _client_for(str(settings.REDIS_URL))


def get_redis() -> redis.Redis:
    factory = import_string(settings.REDIS_CLIENT_FACTORY)
    client: redis.Redis = factory()
    return client
