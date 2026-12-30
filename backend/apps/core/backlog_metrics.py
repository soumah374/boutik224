"""Arriérés lus en base à chaque lecture de /metrics (BE-021-e).

Un compteur en mémoire ne convient pas : il ignore ce qui attendait avant un redémarrage. Chaque
module déclare sa source avec `register_backlog` ; une source rend des nombres, jamais une donnée
personnelle ni un identifiant. Une source en panne n'efface pas la page : `boutik_backlog_up` passe
à 0.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime

from django.db import OperationalError, connection, transaction
from django.db.models import Count, Min
from django.utils import timezone

from .models import FailedEvent, OutboxEvent

logger = logging.getLogger(__name__)

Source = Callable[[], dict[str, float]]
_SOURCES: dict[str, Source] = {}
STATEMENT_TIMEOUT = "2s"


def register_backlog(name: str, source: Source) -> None:
    _SOURCES[name] = source


def age_seconds(oldest: datetime | None) -> float:
    """0 quand rien n'attend : une règle d'alerte se lit alors sans cas particulier."""
    return 0.0 if oldest is None else max((timezone.now() - oldest).total_seconds(), 0.0)


def _outbox() -> dict[str, float]:
    pending = OutboxEvent.objects.filter(published_at__isnull=True)
    found = pending.aggregate(count=Count("pk"), oldest=Min("created_at"))
    return {
        "boutik_outbox_pending": found["count"],
        "boutik_outbox_oldest_pending_age_seconds": age_seconds(found["oldest"]),
    }


def _failed_events() -> dict[str, float]:
    failed = FailedEvent.objects.filter(status=FailedEvent.Status.FAILED)
    return {"boutik_failed_events": failed.count()}


register_backlog("outbox", _outbox)
register_backlog("failed_events", _failed_events)


def _read(source: Source) -> dict[str, float]:
    """Requêtes bornées : Prometheus abandonne par défaut un relevé après 10 secondes, et toutes les
    autres mesures de l'API seraient perdues avec celles-ci."""
    with transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("SELECT set_config('statement_timeout', %s, true)", [STATEMENT_TIMEOUT])
        return source()


def backlog_values() -> dict[str, float]:
    values: dict[str, float] = {}
    up = 1.0
    for name, source in list(_SOURCES.items()):
        try:
            values.update(_read(source))
        except Exception as error:  # la page doit rester lisible quand la base est en panne
            up = 0.0
            logger.error(
                "backlog_metrics_failed",
                extra={"source": name, "error_type": type(error).__name__},
            )
            if isinstance(error, OperationalError):
                break  # base injoignable ou bloquée : les autres sources attendraient aussi
    return {**values, "boutik_backlog_up": up}


def backlog_page() -> bytes:
    """Format texte de Prometheus, à ajouter à la page de `metrics_view`."""
    lines = []
    for name, value in backlog_values().items():
        lines += [f"# TYPE {name} gauge", f"{name} {float(value)}"]
    return ("\n".join(lines) + "\n").encode()
