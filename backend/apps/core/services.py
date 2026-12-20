"""Services transverses : contrôle de santé, relais outbox, consommation idempotente."""

import logging
import uuid
from typing import Any

from django.core.cache import cache
from django.db import connection, transaction
from django.utils import timezone

from .events import EventHandler
from .models import ProcessedEvent
from .publishers import EventPublisher
from .selectors import pending_events

logger = logging.getLogger(__name__)


def _database_ok() -> bool:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:
        logger.exception("Health check : base de données indisponible")
        return False
    return True


def _redis_ok() -> bool:
    key = f"health:{uuid.uuid4().hex}"
    try:
        cache.set(key, "1", timeout=5)
        ok = cache.get(key) == "1"
        cache.delete(key)
    except Exception:
        logger.exception("Health check : Redis indisponible")
        return False
    return ok


def check_health() -> dict[str, str]:
    """État de chaque dépendance ("ok" ou "error"), sans détail interne."""
    return {
        "database": "ok" if _database_ok() else "error",
        "redis": "ok" if _redis_ok() else "error",
    }


# --- Outbox : relais et consommation idempotente ---------------------------------------------

MAX_ERROR_LENGTH = 500


def relay_pending_events(publisher: EventPublisher, batch_size: int = 100) -> int:
    """Publie les événements en attente ; retourne le nombre publié avec succès.

    Les lignes sont verrouillées (FOR UPDATE SKIP LOCKED) : deux relais concurrents ne
    traitent jamais le même événement. Un échec laisse la ligne en attente (tentatives
    incrémentées, erreur conservée) sans bloquer les suivantes.
    """
    published = 0
    with transaction.atomic():
        batch = list(
            pending_events().select_for_update(skip_locked=True)[:batch_size],
        )
        for event in batch:
            event.attempts += 1
            try:
                publisher.publish(str(event.uid), event.event_type, event.payload)
            except Exception as exc:
                event.last_error = f"{type(exc).__name__}: {exc}"[:MAX_ERROR_LENGTH]
                logger.warning(
                    "Outbox : échec de publication (event=%s, tentative=%s)",
                    event.uid,
                    event.attempts,
                )
            else:
                event.published_at = timezone.now()
                event.last_error = ""
                published += 1
            event.save(update_fields=["attempts", "published_at", "last_error"])
    return published


def consume_event(
    event_id: str,
    consumer: str,
    handler: EventHandler,
    payload: dict[str, Any],
) -> bool:
    """Exécute `handler` au plus une fois par (événement, consommateur).

    Retourne False si l'événement a déjà été traité. Le marquage et le traitement partagent
    une transaction : si le handler échoue, rien n'est enregistré et la nouvelle livraison
    pourra le rejouer.
    """
    parsed_id = uuid.UUID(event_id)  # ValueError si invalide
    with transaction.atomic():
        _, created = ProcessedEvent.objects.get_or_create(event_id=parsed_id, consumer=consumer)
        if not created:
            return False
        handler(event_id, payload)
    return True
