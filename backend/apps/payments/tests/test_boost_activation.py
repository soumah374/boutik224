"""Activation du boost sur paiement confirmé (BE-048)."""

import pytest
from freezegun import freeze_time

from apps.listings import listing_services
from apps.payments import services
from apps.referentials.tests.factories import CommuneFactory
from apps.shops import services as shop_services

from .boost_helpers import (
    T0,
    WEEK,
    confirm,
    day,
    deliver_paid,
    order_for,
    reload,
    reload_order,
)
from .helpers import published_listing
from .threads import meeting, together

pytestmark = pytest.mark.django_db


@freeze_time(T0)
def test_a_confirmed_payment_boosts_the_listing_at_once():
    listing, zone = published_listing(), CommuneFactory()
    order = order_for(listing, zone)
    confirm(order)

    deliver_paid(order)

    listing, order = reload(listing), reload_order(order)
    assert listing.status == "boosted"
    assert listing.boost_commune_id == zone.pk
    assert listing.boosted_until == T0 + WEEK
    assert order.status == "service_activated"
    assert (order.duration_days, order.amount) == (7, 1_000)


def test_the_boost_lasts_the_whole_duration_from_its_start():
    with freeze_time(T0):
        listing = published_listing()
        order = order_for(listing, CommuneFactory())
        confirm(order)
    with freeze_time(day(0, hours=3)):
        deliver_paid(order)

    assert reload(listing).boosted_until == day(7, hours=3)


@freeze_time(T0)
def test_a_replayed_event_never_extends_the_boost():
    listing = published_listing()
    order = order_for(listing, CommuneFactory())
    confirm(order)

    deliver_paid(order)
    deliver_paid(order)

    assert reload(listing).boosted_until == T0 + WEEK


def _suspend_listing(listing):
    listing_services.suspend_listing(listing.pk)


def _sell(listing):
    listing_services.mark_sold(listing.shop.owner, listing.pk)


def _suspend_shop(listing):
    shop_services.suspend_shop(listing.shop_id)


@freeze_time(T0)
@pytest.mark.parametrize(
    ("make_unavailable", "status"),
    [(_suspend_listing, "suspended"), (_sell, "sold"), (_suspend_shop, "published")],
)
def test_an_unavailable_listing_is_not_boosted_and_the_order_waits(make_unavailable, status):
    listing = published_listing()
    order = order_for(listing, CommuneFactory())
    confirm(order)
    make_unavailable(listing)

    deliver_paid(order)

    listing = reload(listing)
    assert (listing.status, listing.boosted_until) == (status, None)
    assert reload_order(order).status == "paid"


@pytest.mark.django_db(transaction=True)
def test_two_workers_activate_only_once(monkeypatch):
    listing = published_listing()
    order = order_for(listing, CommuneFactory())
    confirm(order)
    monkeypatch.setattr(
        listing_services.selectors,
        "locked_listing",
        meeting(listing_services.selectors.locked_listing),
    )

    outcomes = together(
        lambda: services.activate_boost(order.pk), lambda: services.activate_boost(order.pk)
    )

    assert [o for o in outcomes if isinstance(o, Exception)] == []
    listing = reload(listing)
    assert 6 < (listing.boosted_until - reload_order(order).paid_at).days + 1 <= 8
    assert reload_order(order).status == "service_activated"
