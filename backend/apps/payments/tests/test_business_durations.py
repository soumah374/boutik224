"""Attente d'un boost payé réglable (BE-065) : celle d'une commande déjà payée ne change pas."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from freezegun import freeze_time

from apps.core.tests.durations import enter
from apps.listings import listing_services
from apps.listings.tests.factories import ListingFactory
from apps.referentials.tests.factories import CommuneFactory
from apps.shops.models import Shop
from apps.trust.tests.helpers import client_for

from .boost_helpers import T0, confirm, day, deliver_paid, order_for, reload_order, sweep
from .helpers import ORDERS_URL, published_listing

pytestmark = pytest.mark.django_db


def waiting_order(listing=None, paid_at=T0):
    """Commande payée dont le boost n'a pas pu démarrer (annonce suspendue)."""
    with freeze_time(paid_at):
        listing = listing or published_listing()
        order = order_for(listing, CommuneFactory())
        listing_services.suspend_listing(listing.pk)
        confirm(order)
        deliver_paid(order)
        listing_services.reinstate_listing(listing.pk)
        listing_services.suspend_listing(listing.pk)
    return reload_order(order)


def published_listing_of(owner):
    shop = Shop.objects.get(owner=owner)
    with freeze_time(T0):
        listing = ListingFactory(shop=shop)
        return listing_services.publish_listing(owner, listing.pk)


def read(order) -> dict:
    return client_for(order.buyer).get(f"{ORDERS_URL}{order.pk}/").json()


def test_a_shorter_wait_applies_to_the_next_payments_only():
    before = waiting_order()
    enter("boost_activation", 3, at=day(1))
    after = waiting_order(paid_at=day(2))

    with freeze_time(day(5)):
        assert read(before)["activate_before"] == f"{day(30):%Y-%m-%dT%H:%M:%SZ}"
        sweep()

    assert reload_order(before).refund_due_at is None
    assert reload_order(after).refund_due_at == day(5)


def test_waiting_for_another_boost_keeps_the_wait_of_the_payment():
    with freeze_time(T0):
        listing = published_listing()
        first = order_for(listing, CommuneFactory(), days=45)
        second = order_for(listing, CommuneFactory())
        confirm(first)
        confirm(second)
    enter("boost_activation", 3, at=day(0, hours=1))

    with freeze_time(day(0, hours=2)):
        deliver_paid(first)
        deliver_paid(second)  # reportée : le boost de l'autre commune dure jusqu'à J+45

    assert reload_order(second).activation_deadline == day(75, hours=2)


def test_the_order_list_reads_the_wait_once():
    first = waiting_order()
    enter("boost_activation", 3, at=day(1))
    client = client_for(first.buyer)

    with freeze_time(day(1)), CaptureQueriesContext(connection) as one:
        client.get(ORDERS_URL)
    for _ in range(2):  # commandes du même acheteur
        waiting_order(published_listing_of(first.buyer))
    with freeze_time(day(1)), CaptureQueriesContext(connection) as three:
        assert len(client.get(ORDERS_URL).json()["results"]) == 3

    assert len(three) == len(one)
