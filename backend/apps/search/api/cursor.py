"""Curseur de recherche : tri, instant de la première page et place du dernier résultat.

Il vient du client : tout ce qui n'a pas la forme attendue est un 404, comme les autres listes.
Il n'est pas signé : le forger ne donne accès qu'aux annonces publiques.
"""

from __future__ import annotations

import base64
import binascii
import json
from datetime import UTC, datetime, timedelta

from rest_framework.exceptions import NotFound

from .. import selectors

_MAX_LENGTH = 200
_INT64 = 2**63
_MAX_AGE = timedelta(hours=24)
_CLOCK_SKEW = timedelta(minutes=1)
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def encode(sort: str, at: datetime, last: selectors.Position) -> str:
    stamp = (at - _EPOCH) // timedelta(microseconds=1)
    payload = [sort, stamp, last.rank, last.key, last.listing_id]
    return base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode()


def decode(cursor: str, sort: str, now: datetime) -> tuple[datetime, selectors.Position]:
    invalid = NotFound("Curseur invalide.")
    if len(cursor) > _MAX_LENGTH:
        raise invalid
    try:
        payload = json.loads(base64.urlsafe_b64decode(cursor.encode("ascii")))
    except (ValueError, binascii.Error):
        raise invalid from None
    if not isinstance(payload, list) or len(payload) != 5 or payload[0] != sort:
        raise invalid
    numbers = payload[1:]
    if not all(type(n) is int and -_INT64 <= n < _INT64 for n in numbers):
        raise invalid
    stamp, rank, key, listing_id = numbers
    age = (now - _EPOCH) // timedelta(microseconds=1) - stamp
    if (
        not -_CLOCK_SKEW // timedelta(microseconds=1)
        <= age
        <= _MAX_AGE // timedelta(microseconds=1)
    ):
        raise invalid
    return _EPOCH + timedelta(microseconds=stamp), selectors.Position(rank, key, listing_id)
