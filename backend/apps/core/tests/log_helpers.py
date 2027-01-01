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
# une empreinte ou un identifiant le contenaient par hasard. Chaque valeur n'est retirée qu'à
# l'endroit précis où le code la produit (nom du champ, préfixe) : la même forme ailleurs reste
# visible, donc un code ou un numéro glissé dans un UUID, une date ou une empreinte aussi.
_HEX64 = r"[0-9a-f]{64}"
_UUID = r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}"
_ISO = r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|[+-]\d\d:\d\d)"
_DATETIME = r"datetime\.datetime\([0-9, ]+(?:, tzinfo=[\w.]+)?\)"


def _compile(*patterns: tuple[str, str, str], flags: int = 0) -> list[re.Pattern[str]]:
    """(ce qui précède, gardé ; la valeur, retirée ; ce qui doit suivre)."""
    return [re.compile(f"({before}){value}(?={after})", flags) for before, value, after in patterns]


_NOISE = _compile(
    ('"timestamp": "', r"[\d-]{10} [\d:]{8},\d{3}", '"'),  # ligne du handler « console »
    (r'_at":\s?"', _ISO, '"'),  # réponse d'API
    (r"_at': ", _DATETIME, ""),  # `values()` et champs d'enregistrement
    (r"""request_id["']: ["']""", r"[0-9a-f]{32}", r"""["']"""),
    ("_hash': '", _HEX64, "'"),
    (r"\btasks\.\w+\[", _UUID, r"\]"),  # identifiant de tâche Celery
    (r"'data': \{'id': '", _UUID, "'"),
    (r"id': UUID\('", _UUID, "'"),
    (r" at ", r"0x[0-9a-f]+", ">"),  # adresse d'un objet dans son `repr`
)
# Contenu de Redis, une clé ou un champ par ligne (`all_redis_content`).
_REDIS_NOISE = _compile(
    (r"^otp:[a-z:-]+?:", rf"{_HEX64}(?::{_HEX64})*", "$"),  # empreintes des clés
    (r"^otp:sms:done:", _UUID, "$"),
    (r"^hash=", _HEX64, "$"),  # HMAC du code
    (r"^issued_at=", r"\d{10}", "$"),
    (r"^ip:", _HEX64, "="),
    (r"^otp:admin:number:[0-9a-f~]+\n\d+:", r"[0-9a-f]{32}", "$"),  # réservation de l'équipe
    flags=re.MULTILINE,
)
_VOLATILE_RECORD_FIELDS = frozenset(
    {"asctime", "created", "msecs", "relativeCreated", "thread", "process"}
)


def _strip(text: str, patterns: list[re.Pattern[str]]) -> str:
    for pattern in patterns:
        text = pattern.sub(r"\1~", text)
    return text


def without_noise(text: str) -> str:
    """Journaux, réponses et lignes de base sans leurs heures, identifiants et empreintes."""
    return _strip(text, _NOISE)


def without_redis_noise(text: str) -> str:
    return _strip(text, _REDIS_NOISE)


def records_text(records: Iterable[logging.LogRecord]) -> str:
    """Tout ce que portent des enregistrements (message, champs, trace), hors horloge et thread."""
    chunks = []
    for record in records:
        fields = {k: v for k, v in vars(record).items() if k not in _VOLATILE_RECORD_FIELDS}
        chunks.append(f"{record.getMessage()} {fields!r} {record.exc_text or ''}")
    return without_noise("\n".join(chunks))
