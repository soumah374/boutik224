"""Écriture d'événements dans l'outbox, dans la même transaction que l'écriture métier."""

from typing import Any

from django.db import connection

from .models import OutboxEvent


class OutboxError(Exception):
    """Mauvais usage de l'outbox (hors transaction)."""


def publish_event(event_type: str, payload: dict[str, Any]) -> OutboxEvent:
    """Enregistre un événement dans l'outbox (aucun envoi direct au broker).

    Doit être appelé dans `transaction.atomic()`.

    Le payload ne doit contenir aucune donnée personnelle (identifiants uniquement).
    """
    if not connection.in_atomic_block:
        raise OutboxError(
            "publish_event() doit être appelé dans une transaction (transaction.atomic)."
        )
    return OutboxEvent.objects.create(event_type=event_type, payload=payload)
