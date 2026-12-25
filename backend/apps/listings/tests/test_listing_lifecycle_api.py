"""Dates d'expiration et d'archivage vues par le propriétaire (BE-025)."""

from datetime import datetime, timedelta

import pytest
from django.utils import timezone

from apps.accounts.tests.factories import ProUserFactory
from apps.listings import lifecycle_services
from apps.listings.models import Listing
from apps.shops import services as shop_services

from .helpers import client_for
from .lifecycle_helpers import published_at_time
from .listing_helpers import active_shop, listing_url, shop_listings_url

pytestmark = pytest.mark.django_db

MINE = "/api/v1/listings/mine/"


@pytest.fixture
def shop(s3):
    return active_shop()


def recent(shop, days: int = 10) -> tuple[int, datetime]:
    written = timezone.now() - timedelta(days=days)
    return published_at_time(shop, written), written


def dates(body: dict) -> tuple[datetime | None, datetime | None]:
    def parse(value: str | None) -> datetime | None:
        return None if value is None else datetime.fromisoformat(value)

    return parse(body["expires_at"]), parse(body["archives_at"])


def read(user, listing_id: int) -> dict:
    return client_for(user).get(listing_url(listing_id)).json()


def test_the_owner_sees_when_a_published_listing_expires(shop, settings):
    listing_id, written = recent(shop)

    for url in (listing_url(listing_id), MINE, shop_listings_url(shop.pk)):
        body = client_for(shop.owner).get(url).json()
        item = body["results"][0] if "results" in body else body
        assert dates(item) == (written + timedelta(days=60), None), url

    settings.LISTING_EXPIRY_DAYS = 30
    assert dates(read(shop.owner, listing_id))[0] == written + timedelta(days=30)


def test_nobody_else_sees_the_dates(shop):
    listing_id, _ = recent(shop)

    for user in (None, ProUserFactory(verified=True)):
        assert dates(read(user, listing_id)) == (None, None)


def test_the_owner_sees_when_an_expired_listing_is_archived(shop):
    listing_id, _ = recent(shop, days=61)
    lifecycle_services.apply_lifecycle()
    expired_at = Listing.objects.get(pk=listing_id).status_changed_at

    assert dates(read(shop.owner, listing_id)) == (None, expired_at + timedelta(days=90))


def test_no_date_while_the_delay_is_frozen_or_without_one(shop):
    listing_id, _ = recent(shop)
    sold_id, _ = recent(shop)
    client_for(shop.owner).post(listing_url(sold_id, "sold/"))
    assert dates(read(shop.owner, sold_id)) == (None, None)

    shop_services.suspend_shop(shop.pk)

    assert dates(read(shop.owner, listing_id)) == (None, None)
