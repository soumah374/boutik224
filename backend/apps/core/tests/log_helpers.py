"""Aide de test : capture ce que le handler « console » réel écrirait."""

import io
import json
import logging
from typing import Any


def console_capture(logger_name: str) -> tuple[logging.Logger, io.StringIO]:
    """Logger isolé reprenant formateur et filtres du handler « console » configuré."""
    source = next(
        (h for h in logging.getLogger().handlers if h.get_name() == "console"),
        None,
    )
    assert source is not None, "handler racine « console » introuvable (LOGGING)"
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(source.formatter)
    for log_filter in source.filters:
        handler.addFilter(log_filter)
    logger = logging.getLogger(logger_name)
    logger.handlers = [handler]
    logger.propagate = False
    logger.setLevel(logging.DEBUG)
    return logger, stream


def json_lines(stream: io.StringIO) -> list[dict[str, Any]]:
    """Chaque ligne écrite doit être un objet JSON valide."""
    return [json.loads(line) for line in stream.getvalue().splitlines() if line.strip()]
