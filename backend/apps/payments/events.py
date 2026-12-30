"""Consommateurs d'événements des paiements."""

from typing import Any

from apps.core.events import register_handler

from . import services


@register_handler(services.EVENT_ORDER_PAID)
def on_order_paid(event_id: str, payload: dict[str, Any]) -> None:
    services.activate_boost(int(payload["order_id"]))
