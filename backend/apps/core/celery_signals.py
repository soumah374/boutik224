"""Celery : propage l'identifiant de requête et applique le masquage aux loggers du worker."""

from __future__ import annotations

import logging
from contextvars import Token
from typing import Any

from celery.signals import (
    after_setup_logger,
    after_setup_task_logger,
    before_task_publish,
    task_postrun,
    task_prerun,
)

from .log_filters import RedactingJsonFormatter, RedactionFilter
from .request_context import (
    RequestIdFilter,
    get_request_id,
    reset_request_id,
    set_request_id,
)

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


def _console_handler() -> logging.Handler | None:
    """Handler « console » de la config LOGGING (formateur JSON + filtres de masquage)."""
    return next((h for h in logging.getLogger().handlers if h.get_name() == "console"), None)


def _protect_handlers(logger: logging.Logger | None = None, **kwargs: Any) -> None:
    """Aligne les handlers posés par Celery sur ceux de la config LOGGING.

    Celery installe sur `celery.task` (idiome `get_task_logger`) et, selon sa config, sur le
    logger racine du worker des handlers au format texte, sans masquage. On leur donne le formateur
    JSON et les filtres `request_id` + `redact` ; l'opération est idempotente.
    """
    if logger is None:
        return
    reference = _console_handler()
    for handler in logger.handlers:
        handler.setFormatter(
            reference.formatter
            if reference is not None and reference.formatter is not None
            else _fallback_formatter()
        )
        for filter_type in (RequestIdFilter, RedactionFilter):
            if not any(isinstance(f, filter_type) for f in handler.filters):
                handler.addFilter(filter_type())


def _fallback_formatter() -> logging.Formatter:
    return RedactingJsonFormatter(
        "%(asctime)s %(levelname)s %(name)s %(message)s %(request_id)s",
        rename_fields={"asctime": "timestamp", "levelname": "level"},
    )


def connect() -> None:
    before_task_publish.connect(_inject_request_id, dispatch_uid="boutik224.rid.publish")
    task_prerun.connect(_adopt_request_id, dispatch_uid="boutik224.rid.prerun")
    task_postrun.connect(_release_request_id, dispatch_uid="boutik224.rid.postrun")
    after_setup_task_logger.connect(_protect_handlers, dispatch_uid="boutik224.log.task_logger")
    after_setup_logger.connect(_protect_handlers, dispatch_uid="boutik224.log.worker_logger")
