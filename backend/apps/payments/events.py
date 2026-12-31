"""Consommateurs d'événements des paiements."""

from typing import Any

from apps.core.events import register_handler

from . import boost_zone, boosts, services


@register_handler(services.EVENT_ORDER_PAID)
def on_order_paid(event_id: str, payload: dict[str, Any]) -> None:
    boosts.activate_boost(int(payload["order_id"]))


@register_handler(boosts.EVENT_BOOST_ACTIVATED)
def on_boost_activated(event_id: str, payload: dict[str, Any]) -> None:
    boosts.notify_buyer(int(payload["order_id"]), "boost_started")


@register_handler(boost_zone.EVENT_BOOST_REFUND_DUE)
def on_boost_refund_due(event_id: str, payload: dict[str, Any]) -> None:
    boosts.notify_buyer(int(payload["order_id"]), "boost_refund_due")
