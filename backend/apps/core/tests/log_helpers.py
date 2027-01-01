"""Aide de test : capture ce que le handler « console » réel écrirait."""

import io
import json
import logging
import re
from collections.abc import Iterable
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


# ------------------------------------------------------------- hasard des tests de fuite (BE-078)
# Un test qui refuse un fragment court (« 621 », un code à 6 chiffres) échouait quand l'heure,
# une empreinte ou un numéro de thread le contenaient par hasard. Seules ces formes-là sont
# retirées : un numéro, un code ou des coordonnées qui fuient restent visibles.
_NOISE = re.compile(
    r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?(?:Z|[+-]\d{2}:\d{2})?"
    r"|datetime\.datetime\(\d[\d, ]*(?:, tzinfo=[\w.]+(?:\([^()]*\))?)?\)"
    r"|[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}"
    r"|(?<![0-9A-Za-z])(?=\d*[a-f])(?:[0-9a-f]{64}|[0-9a-f]{32})(?![0-9A-Za-z])"
    r"|(?<![0-9A-Za-z])0x[0-9a-f]{6,}"  # adresse mémoire, pas « x500x » d'un jeton
)
_VOLATILE_RECORD_FIELDS = frozenset(
    {"asctime", "created", "msecs", "relativeCreated", "thread", "process"}
)


def without_noise(text: str) -> str:
    """Le texte sans ses dates et heures, UUID, empreintes et adresses mémoire."""
    return _NOISE.sub("~", text)


def records_text(records: Iterable[logging.LogRecord]) -> str:
    """Tout ce que portent des enregistrements (message, champs, trace), hors horloge et thread."""
    chunks = []
    for record in records:
        fields = {k: v for k, v in vars(record).items() if k not in _VOLATILE_RECORD_FIELDS}
        chunks.append(f"{record.getMessage()} {fields!r} {record.exc_text or ''}")
    return without_noise("\n".join(chunks))
