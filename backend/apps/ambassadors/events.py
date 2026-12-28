"""Consommateurs d'événements des ambassadeurs."""

from typing import Any

from apps.core.events import register_handler

from . import services


@register_handler("shop.status_changed")
def on_shop_status_changed(event_id: str, payload: dict[str, Any]) -> None:
    if payload["to"] == "active":
        services.record_activation(int(payload["shop_id"]))
