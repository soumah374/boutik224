"""Propage l'identifiant de requête du producteur vers la tâche Celery."""

from __future__ import annotations

from contextvars import Token
from typing import Any

from celery.signals import before_task_publish, task_postrun, task_prerun

from .request_context import get_request_id, reset_request_id, set_request_id

_HEADER = "request_id"
_tokens: dict[str, Token[str | None]] = {}


def _inject_request_id(sender: Any = None, headers: dict | None = None, **kwargs: Any) -> None:
    request_id = get_request_id()
    if headers is not None and request_id:
        headers[_HEADER] = request_id


def _adopt_request_id(
    sender: Any = None, task_id: str | None = None, task: Any = None, **kwargs: Any
) -> None:
    request_id = task.request.get(_HEADER) if task is not None else None
    if request_id and task_id:
        _tokens[task_id] = set_request_id(request_id)


def _release_request_id(sender: Any = None, task_id: str | None = None, **kwargs: Any) -> None:
    token = _tokens.pop(task_id, None) if task_id else None
    if token is not None:
        reset_request_id(token)


def connect() -> None:
    before_task_publish.connect(_inject_request_id, dispatch_uid="boutik224.rid.publish")
    task_prerun.connect(_adopt_request_id, dispatch_uid="boutik224.rid.prerun")
    task_postrun.connect(_release_request_id, dispatch_uid="boutik224.rid.postrun")
