"""Consommateurs d'événements du module : `media.uploaded` lance le traitement des miniatures,
`media.ready` et `media.failed` font avancer les annonces en traitement."""

import uuid
from typing import Any

from apps.core.events import register_handler

from . import listing_services
from .tasks import process_media, purge_user_media


@register_handler("media.uploaded")
def on_media_uploaded(event_id: str, payload: dict[str, Any]) -> None:
    process_media.delay(str(payload["media_id"]))


@register_handler("account.anonymized")
def on_account_anonymized(event_id: str, payload: dict[str, Any]) -> None:
    """RGPD : les médias d'un compte anonymisé (photos, visages possibles) sont supprimés.

    Les annonces sont déjà effacées dans la transaction de suppression ; ce rejeu couvre une
    suppression faite par une version antérieure (déploiement progressif)."""
    listing_services.erase_owner_listings(int(payload["user_id"]))
    purge_user_media.delay(int(payload["user_id"]))


@register_handler("media.ready")
@register_handler("media.failed")
def on_media_settled(event_id: str, payload: dict[str, Any]) -> None:
    listing_services.on_media_settled(uuid.UUID(str(payload["media_id"])))
