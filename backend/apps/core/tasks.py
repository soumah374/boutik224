"""Tâches Celery transverses : relais de l'outbox et dispatch des événements."""

from typing import Any

from celery import shared_task

from .events import handlers_for
from .publishers import get_publisher
from .services import consume_event, relay_pending_events
from .sms_service import refresh_pending_statuses


@shared_task(name="apps.core.tasks.relay_outbox")
def relay_outbox() -> int:
    """Relais périodique (beat) : publie les événements outbox en attente."""
    return relay_pending_events(get_publisher())


@shared_task(name="apps.core.tasks.dispatch_event")
def dispatch_event(event_id: str, event_type: str, payload: dict[str, Any]) -> None:
    """Reçoit un événement (au moins une fois) et l'exécute une seule fois par handler."""
    for handler in handlers_for(event_type):
        consumer = f"{handler.__module__}.{handler.__qualname__}"
        consume_event(event_id, consumer, handler, payload)


@shared_task(name="apps.core.tasks.refresh_sms_statuses")
def refresh_sms_statuses() -> int:
    """Rafraîchissement périodique (beat) du statut des SMS récents non finaux."""
    return refresh_pending_statuses()
