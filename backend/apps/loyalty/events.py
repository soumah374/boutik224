"""Consommateurs d'événements de la fidélité."""

from typing import Any

from apps.core.events import register_handler

from . import services


@register_handler("account.anonymized")
def on_account_anonymized(event_id: str, payload: dict[str, Any]) -> None:
    """RGPD, filet de sécurité : le programme est déjà effacé dans la transaction de suppression."""
    services.erase_owner_program(int(payload["user_id"]))


def on_transaction_confirmed(event_id: str, payload: dict[str, Any]) -> None: ...


def on_transaction_cancelled(event_id: str, payload: dict[str, Any]) -> None: ...


def on_client_linked(event_id: str, payload: dict[str, Any]) -> None: ...
