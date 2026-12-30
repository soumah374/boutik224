"""Consommateurs d'événements de la fidélité."""

from typing import Any

from apps.core.events import register_handler

from . import credit_services, services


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
