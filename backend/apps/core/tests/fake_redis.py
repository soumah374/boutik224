"""Faux Redis en mémoire pour les tests (fakeredis) : un seul serveur partagé par processus."""

import fakeredis
import redis

_server = fakeredis.FakeServer()


def factory() -> redis.Redis:
    return fakeredis.FakeRedis(server=_server, decode_responses=True)


def reset() -> None:
    factory().flushall()


def broken_factory() -> redis.Redis:
    """Redis injoignable : toute commande lève `redis.ConnectionError`."""
    return redis.Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.05)
