"""Tâches des notifications : envoi, reprise des envois perdus, purge de l'historique."""

from __future__ import annotations

import logging
from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from . import delivery
from .models import Notification

logger = logging.getLogger(__name__)

SWEEP_BATCH_SIZE = 500
PURGE_BATCH_SIZE = 1000
# Laisse au premier message le temps d'arriver avant d'en publier un autre.
SWEEP_GRACE = timedelta(seconds=60)


@shared_task(name="apps.core.notifications.tasks.deliver_notification")
def deliver_notification(notification_id: int) -> None:
    delay = delivery.deliver(notification_id)
    if delay is not None:
        deliver_notification.apply_async(args=[notification_id], countdown=delay)


def _release_interrupted() -> list[int]:
    """Bail expiré : on réessaie, sauf SMS peut-être parti ou essais épuisés (échec)."""
    State = Notification.State
    now = timezone.now()
    released = []
    with transaction.atomic():
        rows = (
            Notification.objects.select_for_update(skip_locked=True)
            .filter(state=State.SENDING, next_attempt_at__lte=now)
            .order_by("next_attempt_at", "pk")[:SWEEP_BATCH_SIZE]
        )
        for row in rows:
            spent = row.attempts >= settings.NOTIFICATION_MAX_ATTEMPTS
            if row.channel == Notification.Channel.SMS or spent:
                row.transition_to(State.FAILED)
                row.reason, row.context, row.finished_at = "interrupted", {}, now
                logger.warning(
                    "notification_interrupted",
                    extra={"notification_id": row.pk, "channel": row.channel},
                )
            else:
                row.transition_to(State.PENDING)
                row.next_attempt_at = now
                released.append(row.pk)
            row.save(update_fields=["state", "reason", "context", "finished_at", "next_attempt_at"])
    return released


@shared_task(name="apps.core.notifications.tasks.resume_notifications")
def resume_notifications() -> int:
    """Filet périodique (beat). Publier deux fois est sans effet : le bail tranche."""
    released = _release_interrupted()
    lost = (
        Notification.objects.filter(
            state=Notification.State.PENDING, next_attempt_at__lte=timezone.now() - SWEEP_GRACE
        )
        .order_by("next_attempt_at", "pk")
        .values_list("pk", flat=True)[:SWEEP_BATCH_SIZE]
    )
    pending = [*released, *lost]
    for pk in pending:
        # Périmés avant la publication suivante : une file en retard ne les traite pas deux fois.
        # Sans aucun worker sur la file, ils s'y accumulent (RabbitMQ ne les jette qu'en tête).
        deliver_notification.apply_async(args=[pk], expires=int(SWEEP_GRACE.total_seconds()))
    return len(pending)


@shared_task(name="apps.core.notifications.tasks.purge_notifications")
def purge_notifications() -> int:
    """Supprime l'historique plus ancien que `NOTIFICATION_RETENTION_DAYS`, par lots."""
    cutoff = timezone.now() - timedelta(days=int(settings.NOTIFICATION_RETENTION_DAYS))
    old = Notification.objects.filter(created_at__lt=cutoff).order_by("created_at")
    total = 0
    while batch := list(old.values_list("pk", flat=True)[:PURGE_BATCH_SIZE]):
        total += Notification.objects.filter(pk__in=batch).delete()[0]
    return total
