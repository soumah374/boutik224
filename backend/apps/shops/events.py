"""Consommateurs d'événements de la vitrine."""

from typing import Any

from apps.core.events import register_handler

from . import audience, services


@register_handler("account.anonymized")
def on_account_anonymized(event_id: str, payload: dict[str, Any]) -> None:
    """RGPD, filet de sécurité : la vitrine est déjà effacée dans la transaction de suppression ;
    ce rejeu couvre une suppression faite par une version antérieure (déploiement progressif)."""
    services.erase_owner_shop(int(payload["user_id"]))


@register_handler("shop.audience_counted")
def on_audience_counted(event_id: str, payload: dict[str, Any]) -> None:
    audience.record_totals(payload["counts"])
