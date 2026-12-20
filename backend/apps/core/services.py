"""Services transverses : contrôles de santé (liveness / readiness), relais outbox,
consommation idempotente."""

import logging
import time
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from django.conf import settings
from django.core.cache import cache
from django.db import connection, connections, transaction
from django.utils import timezone
from kombu import Connection

from .events import EventHandler
from .models import ProcessedEvent
from .publishers import EventPublisher
from .selectors import pending_events

logger = logging.getLogger(__name__)

DEFAULT_CHECK_TIMEOUT = 2.0


def _check_timeout() -> float:
    return float(getattr(settings, "HEALTH_CHECK_TIMEOUT", DEFAULT_CHECK_TIMEOUT))


def _database_ok() -> bool:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception as exc:
        # Seul le type est journalisé : le message peut contenir une URL de connexion.
        logger.warning("Health check : base de données indisponible (%s)", type(exc).__name__)
        return False
    return True


def _redis_ok() -> bool:
    key = f"health:{uuid.uuid4().hex}"
    try:
        cache.set(key, "1", timeout=5)
        ok = cache.get(key) == "1"
        cache.delete(key)
    except Exception as exc:
        logger.warning("Health check : Redis indisponible (%s)", type(exc).__name__)
        return False
    return ok


def _broker_ok() -> bool:
    """Connexion au broker Celery (kombu), sans publier ni consommer de message."""
    timeout = _check_timeout()
    try:
        with Connection(settings.CELERY_BROKER_URL, connect_timeout=timeout) as broker:
            broker.ensure_connection(max_retries=1, timeout=timeout)
    except Exception as exc:
        logger.warning("Health check : bus de messages indisponible (%s)", type(exc).__name__)
        return False
    return True


def check_health() -> dict[str, str]:
    """État de la base et de Redis (endpoint historique /api/v1/health/)."""
    return {
        "database": "ok" if _database_ok() else "error",
        "redis": "ok" if _redis_ok() else "error",
    }


def _closing_connections(check: Callable[[], bool]) -> Callable[[], bool]:
    def run() -> bool:
        try:
            return check()
        finally:
            connections.close_all()  # la connexion du thread ne doit pas fuir

    return run


def check_readiness() -> dict[str, str]:
    """État de la base, de Redis et du bus ; chaque contrôle est borné dans le temps.

    Les contrôles s'exécutent en parallèle ; un contrôle qui dépasse `HEALTH_CHECK_TIMEOUT`
    secondes est déclaré en erreur sans attendre sa fin.
    """
    checks: dict[str, Callable[[], bool]] = {
        "database": _database_ok,
        "redis": _redis_ok,
        "broker": _broker_ok,
    }
    pool = ThreadPoolExecutor(max_workers=len(checks), thread_name_prefix="health")
    futures = {name: pool.submit(_closing_connections(fn)) for name, fn in checks.items()}
    deadline = time.monotonic() + _check_timeout()
    results: dict[str, str] = {}
    for name, future in futures.items():
        try:
            ok = future.result(timeout=max(0.0, deadline - time.monotonic()))
        except Exception:
            ok = False
            logger.warning("Health check : %s en dépassement de délai ou en échec", name)
        results[name] = "ok" if ok else "error"
    pool.shutdown(wait=False, cancel_futures=True)
    return results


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
