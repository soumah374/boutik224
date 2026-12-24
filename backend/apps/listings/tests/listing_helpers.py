"""Aides des tests des annonces (BE-024)."""

from typing import cast

from apps.accounts.models import User
from apps.core.models import OutboxEvent
from apps.core.tasks import dispatch_event
from apps.listings.models import Listing, Media
from apps.listings.tests.factories import MediaFactory
from apps.referentials.tests.factories import CategoryFactory
from apps.shops.tests.factories import ActiveShopFactory

LISTINGS_URL = "/api/v1/listings/"


def listing_url(listing_id: int, suffix: str = "") -> str:
    return f"{LISTINGS_URL}{listing_id}/{suffix}"


def shop_listings_url(shop_id: int) -> str:
    return f"/api/v1/shops/{shop_id}/listings/"


def active_shop(**owner_fields):
    fields = {f"owner__{key}": value for key, value in owner_fields.items()}
    return ActiveShopFactory(**fields)


def owner_of(shop) -> User:
    return shop.owner


def payload(**overrides) -> dict:
    data = {
        "kind": "product",
        "title": "Boubou brodé",
        "description": "Bazin riche, fait à la main.",
        "price": 150_000,
        "category": CategoryFactory().code,
        "stock": 3,
    }
    data.update(overrides)
    return data


def media(owner, state: str = "ready"):
    """Média d'`owner` amené à l'état voulu par la machine d'états."""
    item = cast(Media, MediaFactory(owner=owner))
    steps = {
        "pending": [],
        "uploaded": ["uploaded"],
        "ready": ["uploaded", "ready"],
        "failed": ["uploaded", "failed"],
        "deleted": ["deleted"],
    }[state]
    item.width, item.height = 1600, 1200
    item.save(update_fields=["width", "height"])
    for target in steps:
        item.transition_to(target)
    return item


def force_status(listing_id: int, state: str) -> None:
    """Arrangement de test seulement, pour les états que l'API n'atteint pas directement."""
    Listing.objects.filter(pk=listing_id).update(status=state)


def deliver(*event_types: str, times: int = 1) -> None:
    """Livre les événements de l'outbox à leurs consommateurs, comme le ferait le relais."""
    events = OutboxEvent.objects.filter(event_type__in=event_types).order_by("id")
    for event in list(events):
        for _ in range(times):
            dispatch_event.apply(args=[str(event.uid), event.event_type, event.payload])


def published_events() -> list[dict]:
    events = OutboxEvent.objects.filter(event_type="listing.published").order_by("id")
    return [event.payload for event in events]
