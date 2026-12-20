"""Cache des listes de référence : charge utile sérialisée + ETag, invalidée à la modification."""

import hashlib
import json
from collections.abc import Callable
from typing import Any

from django.conf import settings
from django.core.cache import cache
from django.db import transaction

KEY_PREFIX = "ref:v1:"
COMMUNES, CATEGORIES, TRADES = "communes", "categories", "trades"
ALL_LISTS = (COMMUNES, CATEGORIES, TRADES)


def _key(name: str) -> str:
    return f"{KEY_PREFIX}{name}"


def get_or_build(name: str, build: Callable[[], Any]) -> dict[str, Any]:
    """Retourne {"etag", "data"} ; `build` n'est appelé (donc la base lue) qu'en cas d'absence."""
    entry = cache.get(_key(name))
    if entry is None:
        data = build()
        body = json.dumps(data, sort_keys=True, separators=(",", ":"))
        etag = f'"{hashlib.sha256(body.encode()).hexdigest()[:32]}"'
        entry = {"etag": etag, "data": data}
        cache.set(_key(name), entry, settings.REFERENTIALS_CACHE_TTL)
    return entry


def invalidate(*names: str) -> None:
    """Supprime les entrées maintenant et de nouveau après le commit.

    La seconde suppression évite qu'une lecture concurrente repeuple le cache avec des données
    d'avant la transaction.
    """
    keys = [_key(n) for n in names]
    cache.delete_many(keys)
    transaction.on_commit(lambda: cache.delete_many(keys))
