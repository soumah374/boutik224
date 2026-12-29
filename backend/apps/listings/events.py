"""Consommateurs d'événements du module : `media.uploaded` lance le traitement des miniatures,
`media.ready` et `media.failed` font avancer les annonces en traitement."""

import uuid
from typing import Any

from apps.core.events import register_handler
from apps.core.notifications import services as notification_services
from apps.shops import services as shop_services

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


@register_handler("listing.expired")
def on_listings_expired(event_id: str, payload: dict[str, Any]) -> None:
    _notify_owner("listing_expired", event_id, payload)


@register_handler("listing.archived")
def on_listings_archived(event_id: str, payload: dict[str, Any]) -> None:
    _notify_owner("listing_archived", event_id, payload)


def _notify_owner(template: str, event_id: str, payload: dict[str, Any]) -> None:
    """Une notification par vitrine et par lot ; l'identifiant d'événement évite les doublons."""
    shop = shop_services.shop_ref(int(payload["shop_id"]))
    if shop is not None:
        notification_services.notify(
            shop.owner_id,
            template,
            {"count": len(payload["listing_ids"])},
            f"{template}:{event_id}",
        )
