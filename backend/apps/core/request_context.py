"""Identifiant de requête propagé par contextvars (logs, tâches Celery)."""

from __future__ import annotations

import logging
from contextvars import ContextVar, Token

NO_REQUEST = "-"

_request_id: ContextVar[str | None] = ContextVar("request_id", default=None)


def get_request_id() -> str | None:
    return _request_id.get()


def set_request_id(value: str | None) -> Token[str | None]:
    return _request_id.set(value)


def reset_request_id(token: Token[str | None]) -> None:
    _request_id.reset(token)


class RequestIdFilter(logging.Filter):
    """Ajoute `request_id` à chaque enregistrement (« - » hors requête)."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = _request_id.get() or NO_REQUEST
        return True
