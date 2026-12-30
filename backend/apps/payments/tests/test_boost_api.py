"""Ce que le propriétaire voit de son boost (BE-048)."""

from datetime import datetime

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from freezegun import freeze_time

from apps.listings import listing_services
from apps.listings.tests.factories import ListingFactory
from apps.referentials.tests.factories import CommuneFactory

from .boost_helpers import T0, boosted, confirm, day, deliver_paid, order_for, sweep
from .helpers import ORDERS_URL, published_listing

pytestmark = pytest.mark.django_db


def seen(api_client, listing, user=None):
    if user is not None:
        api_client.force_authenticate(user)
    return api_client.get(f"/api/v1/listings/{listing.pk}/").json()


def order_seen(api_client, order):
    api_client.force_authenticate(order.buyer)
    return api_client.get(f"{ORDERS_URL}{order.pk}/").json()


def test_the_owner_alone_sees_the_end_of_the_boost(api_client):
    zone = CommuneFactory(code="kaloum", name="Kaloum")
    with freeze_time(T0):
        listing, _ = boosted(zone)
    with freeze_time(day(1)):
        assert seen(api_client, listing)["boost"] is None
        boost = seen(api_client, listing, listing.shop.owner)["boost"]

    assert boost["commune"] == {"code": "kaloum", "name": "Kaloum"}
    assert datetime.fromisoformat(boost["ends_at"]) == day(7)
    assert (boost["paused"], boost["remaining_seconds"]) == (False, None)


def test_a_paused_boost_shows_the_time_left_and_no_end_date(api_client):
    with freeze_time(T0):
        listing, _ = boosted()
    with freeze_time(day(2)):
        listing_services.suspend_listing(listing.pk)
    with freeze_time(day(20)):
        data = seen(api_client, listing, listing.shop.owner)

    assert data["status"] == "suspended"
    assert data["boost"]["ends_at"] is None
    assert data["boost"]["paused"] is True
    assert data["boost"]["remaining_seconds"] == 5 * 86_400


def test_no_boost_is_shown_once_it_is_over(api_client):
    with freeze_time(T0):
        listing, _ = boosted()
    with freeze_time(day(7)):
        assert seen(api_client, listing, listing.shop.owner)["boost"] is None


def test_the_order_tells_that_the_boost_is_waiting_then_to_refund(api_client):
    with freeze_time(T0):
        listing = published_listing()
        order = order_for(listing, CommuneFactory())
        assert order_seen(api_client, order)["boost_state"] is None
        confirm(order)
        listing_services.suspend_listing(listing.pk)
        deliver_paid(order)
        waiting = order_seen(api_client, order)
    with freeze_time(day(30)):
        sweep()
        lost = order_seen(api_client, order)

    assert waiting["boost_state"] == "waiting"
    assert datetime.fromisoformat(waiting["activate_before"]) == day(30)
    assert (lost["boost_state"], lost["activate_before"]) == ("to_refund", None)


def test_the_order_follows_the_boost_until_its_end(api_client):
    with freeze_time(T0):
        _, order = boosted()
        active = order_seen(api_client, order)
    with freeze_time(day(7)):
        sweep()
        over = order_seen(api_client, order)

    assert (active["boost_state"], active["activate_before"]) == ("active", None)
    assert over["boost_state"] == "completed"


@pytest.mark.parametrize("url", [ORDERS_URL, "/api/v1/listings/mine/"])
def test_lists_do_not_query_per_boost(api_client, url):
    listing, _ = boosted()
    owner = listing.shop.owner
    api_client.force_authenticate(owner)

    def queries() -> int:
        with CaptureQueriesContext(connection) as context:
            assert api_client.get(url).status_code == 200
        return len(context)

    before = queries()
    for _ in range(2):
        other = published_listing_of(listing.shop)
        order = order_for(other, CommuneFactory())
        confirm(order)
        deliver_paid(order)

    assert queries() == before


def published_listing_of(shop):
    item = ListingFactory(shop=shop)
    return listing_services.publish_listing(shop.owner, item.pk)
