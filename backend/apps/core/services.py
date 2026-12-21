"""Services transverses : contrôles de santé (liveness / readiness), relais outbox,
consommation idempotente."""

import logging
import time
import uuid
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from typing import Any

from django.conf import settings
from django.core.cache import cache
from django.db import connection, connections, transaction
from django.utils import timezone
from kombu import Connection

from .events import EventHandler
from .log_filters import redact_text
from .models import FailedEvent, ProcessedEvent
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


# --- Reprise des handlers en échec -------------------------------------------------------------


def consumer_name(handler: EventHandler) -> str:
    return f"{handler.__module__}.{handler.__qualname__}"


def retry_delay(attempt: int) -> float:
    """Attente avant l'essai suivant, après l'échec numéro `attempt` (exponentielle, plafonnée)."""
    exponent = min(attempt - 1, 30)  # borné : 2**n dépasserait la capacité d'un float
    delay = settings.EVENT_HANDLER_BACKOFF_BASE * 2**exponent
    return float(min(delay, settings.EVENT_HANDLER_BACKOFF_MAX))


def has_attempts_left(attempt: int) -> bool:
    return attempt < settings.EVENT_HANDLER_MAX_ATTEMPTS


def _safe_error(exc: Exception) -> str:
    """Type + message masqués (le message d'un handler peut contenir un numéro ou un jeton)."""
    return redact_text(f"{type(exc).__name__}: {exc}")[:MAX_ERROR_LENGTH]


def record_handler_failure(
    event_id: str,
    event_type: str,
    consumer: str,
    payload: dict[str, Any],
    exc: Exception,
    *,
    final: bool,
) -> FailedEvent:
    """Conserve l'échec : en reprise (`retrying`) ou définitif (`failed`, rejouable)."""
    status = FailedEvent.Status.FAILED if final else FailedEvent.Status.RETRYING
    failed, _ = FailedEvent.objects.get_or_create(
        event_id=uuid.UUID(event_id),
        consumer=consumer,
        defaults={"event_type": event_type, "payload": payload},
    )
    failed.attempts += 1
    failed.status = status
    failed.last_error = _safe_error(exc)
    failed.save(update_fields=["attempts", "status", "last_error", "updated_at"])
    return failed


def record_lost_delivery(
    event_id: str, event_type: str, consumer: str, payload: dict[str, Any]
) -> bool:
    """Compte une livraison interrompue (processus du worker perdu) ; dit s'il faut exécuter.

    Celery remet sans limite en file le message d'un processus perdu. Sans ce compteur, un
    handler qui tue son processus à chaque fois (mémoire) tournerait sans fin et bloquerait les
    autres. Retourne False si l'événement est déjà traité ou en échec définitif (essais épuisés,
    rejouable).
    """
    parsed_id = uuid.UUID(event_id)
    if ProcessedEvent.objects.filter(event_id=parsed_id, consumer=consumer).exists():
        resolve_failure(event_id, consumer)
        return False
    with transaction.atomic():
        FailedEvent.objects.get_or_create(
            event_id=parsed_id,
            consumer=consumer,
            defaults={"event_type": event_type, "payload": payload},
        )
        failed = FailedEvent.objects.select_for_update().get(event_id=parsed_id, consumer=consumer)
        if failed.status == FailedEvent.Status.FAILED:
            return False  # définitif : seul un rejeu explicite le relance
        failed.lost_deliveries += 1
        exhausted = failed.lost_deliveries >= settings.EVENT_HANDLER_MAX_ATTEMPTS
        failed.attempts += 1
        failed.status = FailedEvent.Status.FAILED if exhausted else FailedEvent.Status.RETRYING
        failed.last_error = "WorkerLost: livraison interrompue"
        failed.save(
            update_fields=["lost_deliveries", "attempts", "status", "last_error", "updated_at"]
        )
    return not exhausted


def mark_failure_final(event_id: str, consumer: str) -> None:
    """Un essai n'a pu être planifié : l'échec devient définitif plutôt que perdu."""
    FailedEvent.objects.filter(event_id=uuid.UUID(event_id), consumer=consumer).update(
        status=FailedEvent.Status.FAILED, updated_at=timezone.now()
    )


def resolve_failure(event_id: str, consumer: str) -> None:
    FailedEvent.objects.filter(
        event_id=uuid.UUID(event_id),
        consumer=consumer,
        status__in=[FailedEvent.Status.RETRYING, FailedEvent.Status.FAILED],
    ).update(status=FailedEvent.Status.RESOLVED, last_error="", updated_at=timezone.now())


def release_stale_failures() -> int:
    """Rend rejouables les reprises sans activité depuis `EVENT_RETRYING_STALE_AFTER` secondes.

    Filet de sécurité si l'essai planifié a disparu (broker recréé, arrêt entre le changement de
    statut et l'envoi). Sans danger si l'essai arrive quand même : le traitement est idempotent.
    """
    limit = timezone.now() - timedelta(seconds=settings.EVENT_RETRYING_STALE_AFTER)
    return FailedEvent.objects.filter(
        status=FailedEvent.Status.RETRYING, updated_at__lt=limit
    ).update(status=FailedEvent.Status.FAILED, updated_at=timezone.now())


class ReplaySchedulingError(Exception):
    """Le rejeu n'a pas pu être envoyé au broker ; l'événement reste en échec définitif."""


def replay_failed_event(failed: FailedEvent) -> None:
    """Rejoue un événement en échec définitif (nouvelle série d'essais, même idempotence).

    La transition `failed` -> `retrying` est atomique : de deux rejeux simultanés, un seul passe
    (ValueError pour l'autre).
    """
    from .tasks import run_event_handler

    claimed = FailedEvent.objects.filter(pk=failed.pk, status=FailedEvent.Status.FAILED).update(
        status=FailedEvent.Status.RETRYING, lost_deliveries=0, updated_at=timezone.now()
    )
    if not claimed:
        raise ValueError("Seul un événement en échec définitif est rejouable.")
    try:
        run_event_handler.apply_async(
            args=[str(failed.event_id), failed.event_type, failed.consumer, failed.payload, 1],
            queue=settings.OUTBOX_EVENTS_QUEUE,
        )
    except Exception as exc:
        mark_failure_final(str(failed.event_id), failed.consumer)
        raise ReplaySchedulingError(type(exc).__name__) from exc


def replay_failed_events(failures: Iterable[FailedEvent]) -> tuple[int, int]:
    """Rejoue chaque ligne indépendamment ; retourne (rejoués, non planifiés)."""
    replayed = unscheduled = 0
    for failed in failures:
        try:
            replay_failed_event(failed)
        except ValueError:
            continue  # déjà repris par un rejeu simultané
        except ReplaySchedulingError as exc:
            unscheduled += 1
            logger.error("Événement : rejeu non planifié (event=%s, %s)", failed.event_id, exc)
        else:
            replayed += 1
    return replayed, unscheduled
