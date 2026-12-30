"""Consommateurs d'événements de la fidélité."""

from typing import Any

from apps.core.events import register_handler
from apps.core.notifications.services import notify

from . import cards, credit_services, reward_services, services


@register_handler("account.anonymized")
def on_account_anonymized(event_id: str, payload: dict[str, Any]) -> None:
    """RGPD, filet de sécurité : le programme est déjà effacé dans la transaction de suppression."""
    services.erase_owner_program(int(payload["user_id"]))


@register_handler("transaction.confirmed")
def on_transaction_confirmed(event_id: str, payload: dict[str, Any]) -> None:
    credit_services.credit_visit(int(payload["transaction_id"]))


@register_handler("transaction.cancelled")
def on_transaction_cancelled(event_id: str, payload: dict[str, Any]) -> None:
    credit_services.withdraw_visit(int(payload["transaction_id"]))


@register_handler("transaction.client_linked")
def on_client_linked(event_id: str, payload: dict[str, Any]) -> None:
    credit_services.link_client(int(payload["transaction_id"]))


def _tell_client(payload: dict[str, Any], template: str) -> None:
    """Une fois par récompense et par message ; rien sans compte."""
    if payload["client_id"] is not None:
        notify(int(payload["client_id"]), template, {}, f"{template}:{payload['reward_id']}")


@register_handler(cards.EVENT_UNLOCKED)
def on_reward_unlocked(event_id: str, payload: dict[str, Any]) -> None:
    _tell_client(payload, "reward_unlocked")


@register_handler(reward_services.EVENT_USED)
def on_reward_used(event_id: str, payload: dict[str, Any]) -> None:
    _tell_client(payload, "reward_used")
