"""Faux Redis en mémoire pour les tests (fakeredis) : un seul serveur partagé par processus."""

import fakeredis
import redis

_server = fakeredis.FakeServer()


def factory() -> redis.Redis:
    return fakeredis.FakeRedis(server=_server, decode_responses=True)


def reset() -> None:
    factory().flushall()
