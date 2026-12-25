"""Aides des tests d'expiration et d'archivage (BE-025) : les annonces passent par les services,
à une date choisie."""

from datetime import UTC, datetime, timedelta

from freezegun import freeze_time

from apps.core.models import OutboxEvent
from apps.listings import listing_services
from apps.listings.models import Listing
from apps.referentials.tests.factories import CategoryFactory

T0 = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


def day(days: float, **delta) -> datetime:
    return T0 + timedelta(days=days, **delta)


def draft_at(shop, when: datetime = T0, **fields) -> int:
    data = {"kind": "product", "title": "Boubou", "price": 1000, "category": CategoryFactory()}
    with freeze_time(when):
        return listing_services.create_listing(shop.owner, **{**data, **fields}).pk


def published_at_time(shop, when: datetime = T0, **fields) -> int:
    listing_id = draft_at(shop, when, **fields)
    with freeze_time(when):
        listing_services.publish_listing(shop.owner, listing_id)
    return listing_id


def status_of(listing_id: int) -> str:
    return Listing.objects.get(pk=listing_id).status


def lifecycle_events(event_type: str) -> list[dict]:
    events = OutboxEvent.objects.filter(event_type=event_type).order_by("id")
    return [event.payload for event in events]
