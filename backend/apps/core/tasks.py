"""Tâches Celery transverses : relais de l'outbox et dispatch des événements."""

import logging
import uuid
from typing import Any

from celery import Task, shared_task
from celery.exceptions import Reject
from django.conf import settings

from .events import EventHandler, handlers_for
from .publishers import get_publisher
from .services import (
    consume_event,
    consumer_name,
    has_attempts_left,
    mark_failure_final,
    record_handler_failure,
    record_lost_delivery,
    relay_pending_events,
    release_stale_failures,
    resolve_failure,
    retry_delay,
)
from .sms_service import refresh_pending_statuses

logger = logging.getLogger(__name__)


@shared_task(name="apps.core.tasks.relay_outbox")
def relay_outbox() -> int:
    """Relais périodique (beat) : publie les événements outbox en attente."""
    return relay_pending_events(get_publisher())


def _deliver(
    event_id: str,
    event_type: str,
    consumer: str,
    handler: EventHandler | None,
    payload: dict[str, Any],
    attempt: int,
) -> None:
    """Un essai d'un handler : succès, ou échec conservé puis nouvel essai planifié."""
    try:
        if handler is None:
            raise LookupError(f"handler introuvable : {consumer}")
        consume_event(event_id, consumer, handler, payload)
    except Exception as exc:
        retry = has_attempts_left(attempt)
        record_handler_failure(event_id, event_type, consumer, payload, exc, final=not retry)
        # Ni message d'exception ni payload dans le journal : seul le type, avec l'identifiant.
        logger.warning(
            "Événement : échec du handler (event=%s, consumer=%s, essai=%s, erreur=%s, %s)",
            event_id,
            consumer,
            attempt,
            type(exc).__name__,
            "nouvel essai planifié" if retry else "échec définitif conservé",
        )
        if retry:
            _schedule_next_attempt(event_id, event_type, consumer, payload, attempt)
        return
    resolve_failure(event_id, consumer)


def _schedule_next_attempt(
    event_id: str, event_type: str, consumer: str, payload: dict[str, Any], attempt: int
) -> None:
    try:
        run_event_handler.apply_async(
            args=[event_id, event_type, consumer, payload, attempt + 1],
            countdown=retry_delay(attempt),
            queue=settings.OUTBOX_EVENTS_QUEUE,
        )
    except Exception as exc:
        mark_failure_final(event_id, consumer)
        logger.error(
            "Événement : essai suivant non planifié, échec définitif conservé (event=%s, %s)",
            event_id,
            type(exc).__name__,
        )


def _is_redelivered(task: Task) -> bool:
    """Le broker a déjà livré ce message : l'exécution précédente a été interrompue."""
    return bool((task.request.delivery_info or {}).get("redelivered"))


def _deliver_safely(
    event_id: str,
    event_type: str,
    consumer: str,
    handler: EventHandler | None,
    payload: dict[str, Any],
    attempt: int,
    *,
    redelivered: bool,
    outages: int = 0,
) -> None:
    """Livre à un handler sans jamais perdre l'événement.

    `_deliver` conserve lui-même les échecs du handler. Une exception qui en sort signifie que
    rien n'a pu être enregistré (base indisponible) : le même essai est replanifié, sans limite de
    nombre et avec un délai plafonné, car une panne d'infrastructure n'use pas les essais.
    """
    try:
        if redelivered and not record_lost_delivery(event_id, event_type, consumer, payload):
            return
        _deliver(event_id, event_type, consumer, handler, payload, attempt)
    except Exception as exc:
        logger.error(
            "Événement : état non enregistré, essai replanifié (event=%s, consumer=%s, erreur=%s)",
            event_id,
            consumer,
            type(exc).__name__,
        )
        run_event_handler.apply_async(
            args=[event_id, event_type, consumer, payload, attempt],
            kwargs={"outages": outages + 1},
            countdown=retry_delay(outages + 1),
            queue=settings.OUTBOX_EVENTS_QUEUE,
        )


def _reject(event_id: str, exc: Exception) -> Reject:
    """Ni base ni broker : le message non acquitté retourne dans la file."""
    logger.error("Événement : message remis en file (event=%s, %s)", event_id, type(exc).__name__)
    return Reject(type(exc).__name__, requeue=True)


@shared_task(bind=True, name="apps.core.tasks.dispatch_event")
def dispatch_event(self: Task, event_id: str, event_type: str, payload: dict[str, Any]) -> None:
    """Reçoit un événement (au moins une fois) et l'exécute une seule fois par handler.

    Chaque handler est isolé : l'échec de l'un n'empêche pas les autres ; il est repris à part
    par `run_event_handler` avec un délai croissant.
    """
    uuid.UUID(event_id)  # identifiant invalide : erreur définitive, inutile de réessayer
    redelivered = _is_redelivered(self)
    unscheduled: Exception | None = None
    for handler in handlers_for(event_type):
        consumer = consumer_name(handler)
        try:
            _deliver_safely(
                event_id, event_type, consumer, handler, payload, 1, redelivered=redelivered
            )
        except Exception as exc:
            unscheduled = exc
    if unscheduled is not None:
        raise _reject(event_id, unscheduled)


@shared_task(bind=True, name="apps.core.tasks.run_event_handler")
def run_event_handler(
    self: Task,
    event_id: str,
    event_type: str,
    consumer: str,
    payload: dict[str, Any],
    attempt: int = 1,
    outages: int = 0,
) -> None:
    """Nouvel essai (ou rejeu manuel) d'un seul handler d'un événement."""
    uuid.UUID(event_id)
    handler = next((h for h in handlers_for(event_type) if consumer_name(h) == consumer), None)
    try:
        _deliver_safely(
            event_id,
            event_type,
            consumer,
            handler,
            payload,
            attempt,
            redelivered=_is_redelivered(self),
            outages=outages,
        )
    except Exception as exc:
        raise _reject(event_id, exc) from exc


@shared_task(name="apps.core.tasks.release_stale_retries")
def release_stale_retries() -> int:
    """Filet périodique (beat) : une reprise disparue redevient un échec rejouable."""
    count = release_stale_failures()
    if count:
        logger.error("Événements : %s reprise(s) sans suite, à rejouer", count)
    return count


@shared_task(name="apps.core.tasks.refresh_sms_statuses")
def refresh_sms_statuses() -> int:
    """Rafraîchissement périodique (beat) du statut des SMS récents non finaux."""
    return refresh_pending_statuses()
