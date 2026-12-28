"""Envoi push par Firebase Cloud Messaging."""

from __future__ import annotations

import enum
from collections.abc import Mapping


class Outcome(enum.Enum):
    SENT = "sent"
    INVALID_TOKEN = "invalid_token"  # jeton à supprimer
    UNAVAILABLE = "unavailable"  # panne : à réessayer
    REJECTED = "rejected"  # refus définitif


def is_configured() -> bool:
    return False


def send(token: str, *, title: str, body: str, data: Mapping[str, str]) -> Outcome:
    raise NotImplementedError
