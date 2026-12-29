"""Consommateurs d'événements des transactions."""

from typing import Any

from apps.core.events import register_handler

from . import services


@register_handler("account.anonymized")
def on_account_anonymized(event_id: str, payload: dict[str, Any]) -> None:
    """RGPD, filet de sécurité : l'effacement a déjà lieu dans la transaction de suppression ;
    ce rejeu couvre une suppression faite par une version antérieure (déploiement progressif)."""
    services.erase_client_data(int(payload["user_id"]))
