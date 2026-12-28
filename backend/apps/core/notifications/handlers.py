"""Consommateurs d'événements des notifications."""

from typing import Any

from apps.core.events import register_handler

from . import services
from .tasks import deliver_notification


@register_handler(services.REQUESTED_EVENT)
def on_notification_requested(event_id: str, payload: dict[str, Any]) -> None:
    deliver_notification.delay(int(payload["notification_id"]))


@register_handler("account.anonymized")
def on_account_anonymized(event_id: str, payload: dict[str, Any]) -> None:
    services.erase_account(int(payload["user_id"]))
