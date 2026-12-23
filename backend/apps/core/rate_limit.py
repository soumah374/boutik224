"""Limitation de débit à fenêtre fixe sur Redis.

Un seul aller-retour transactionnel (MULTI/EXEC) : `INCR`, `EXPIRE … NX` (n'arme l'expiration
que si la clé n'en a pas : première requête, ou clé orpheline d'un crash), `TTL`. Atomique donc
sûr en concurrence (multi-workers), sans script Lua. Redis >= 7 requis pour `NX`.
Les requêtes refusées incrémentent aussi le compteur mais ne prolongent jamais la fenêtre.
Les erreurs Redis (`redis.RedisError`) sont propagées : à l'appelant de choisir fail-open ou
fail-closed.
"""

from __future__ import annotations

from dataclasses import dataclass

from .redis_client import get_redis


@dataclass(frozen=True)
class RateLimitResult:
    allowed: bool
    count: int
    retry_after: int  # secondes avant la fin de la fenêtre (>= 1)


def hit(key: str, *, limit: int, window_seconds: int) -> RateLimitResult:
    pipe = get_redis().pipeline(transaction=True)
    pipe.incr(key)
    pipe.expire(key, window_seconds, nx=True)
    pipe.ttl(key)
    count, _, ttl = pipe.execute()
    return RateLimitResult(allowed=count <= limit, count=count, retry_after=max(int(ttl), 1))


def refund(key: str, *, window_seconds: int) -> None:
    """Rend une requête comptée par `hit` (ex. : elle a finalement réussi).

    Compter d'abord puis rembourser garde la limite stricte sous concurrence : les requêtes en
    cours sont comptées. La fenêtre n'est pas prolongée. Si elle s'est achevée entre-temps,
    `SET … NX EX` évite un compteur négatif ou sans expiration.
    """
    pipe = get_redis().pipeline(transaction=True)
    pipe.set(key, 1, nx=True, ex=window_seconds)
    pipe.decr(key)
    pipe.execute()
