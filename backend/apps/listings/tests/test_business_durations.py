"""Expiration et archivage réglables en base (BE-065) : un changement vaut pour la suite."""

from datetime import timedelta

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from freezegun import freeze_time

from apps.accounts.tests.factories import ProUserFactory
from apps.core.tests.durations import enter
from apps.listings import lifecycle_services
from apps.shops.tests.factories import ActiveShopFactory
from apps.trust.tests.helpers import client_for

from .lifecycle_helpers import day, published_at_time, status_of

pytestmark = pytest.mark.django_db

MINE = "/api/v1/listings/mine/"


@pytest.fixture
def shop():
    return ActiveShopFactory(owner=ProUserFactory(verified=True))


def run_at(when) -> None:
    with freeze_time(when):
        lifecycle_services.apply_lifecycle()


def test_a_shorter_expiry_does_not_expire_the_listings_already_refreshed(shop):
    before = published_at_time(shop)
    enter("listing_expiry", 30, at=day(10))
    after = published_at_time(shop, day(11))

    run_at(day(41))

    assert (status_of(before), status_of(after)) == ("published", "expired")
    run_at(day(60, seconds=-1))
    assert status_of(before) == "published"
    run_at(day(60))
    assert status_of(before) == "expired"


def test_a_longer_expiry_applies_to_the_next_refreshes_only(shop):
    before = published_at_time(shop)
    enter("listing_expiry", 120, at=day(10))
    after = published_at_time(shop, day(11))

    run_at(day(70))

    assert (status_of(before), status_of(after)) == ("expired", "published")


def test_a_shorter_archiving_delay_keeps_the_announced_date_of_expired_listings(shop):
    before = published_at_time(shop)
    run_at(day(60))
    enter("listing_archive", 10, at=day(61))
    after = published_at_time(shop, day(2))
    run_at(day(62))

    run_at(day(75))

    assert (status_of(before), status_of(after)) == ("expired", "archived")
    run_at(day(150))
    assert status_of(before) == "archived"


def test_the_owner_sees_the_dates_that_will_be_applied(shop):
    before = published_at_time(shop)
    enter("listing_expiry", 30, at=day(10))
    after = published_at_time(shop, day(11))

    with freeze_time(day(12)):
        rows = client_for(shop.owner).get(MINE).json()["results"]

    dates = {row["id"]: row["expires_at"] for row in rows}
    assert dates[before] == f"{day(60):%Y-%m-%dT%H:%M:%SZ}"
    assert dates[after] == f"{day(41):%Y-%m-%dT%H:%M:%SZ}"


def test_the_announced_archiving_date_is_not_brought_forward_by_a_change(shop):
    listing_id = published_at_time(shop)
    run_at(day(60))
    enter("listing_archive", 10, at=day(61))

    with freeze_time(day(62)):
        (row,) = client_for(shop.owner).get(MINE).json()["results"]

    assert (row["id"], row["archives_at"]) == (listing_id, f"{day(150):%Y-%m-%dT%H:%M:%SZ}")


def test_the_list_reads_the_durations_once(shop):
    published_at_time(shop)
    enter("listing_expiry", 30)
    client = client_for(shop.owner)

    with CaptureQueriesContext(connection) as one:
        client.get(MINE)
    for _ in range(3):
        published_at_time(shop, day(1) - timedelta(hours=1))
    with CaptureQueriesContext(connection) as four:
        assert len(client.get(MINE).json()["results"]) == 4

    assert len(four) == len(one)
