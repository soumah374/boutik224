"""Consommateurs d'événements de la vitrine."""

from typing import Any

from apps.core.events import register_handler

from . import services


@register_handler("account.anonymized")
def on_account_anonymized(event_id: str, payload: dict[str, Any]) -> None:
    """RGPD : la galerie (légendes libres) d'un compte anonymisé est effacée."""
    services.purge_owner_realizations(int(payload["user_id"]))
