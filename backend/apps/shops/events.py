"""Consommateurs d'événements de la vitrine."""

from datetime import date
from typing import Any

from apps.core.events import register_handler

from . import audience, services


@register_handler("account.anonymized")
def on_account_anonymized(event_id: str, payload: dict[str, Any]) -> None:
    """RGPD, filet de sécurité : la vitrine est déjà effacée dans la transaction de suppression ;
    ce rejeu couvre une suppression faite par une version antérieure (déploiement progressif)."""
    services.erase_owner_shop(int(payload["user_id"]))


@register_handler("shop.interaction")
def on_shop_interaction(event_id: str, payload: dict[str, Any]) -> None:
    day = date.fromisoformat(str(payload["day"]))
    audience.count_interaction(int(payload["shop_id"]), str(payload["kind"]), day)
