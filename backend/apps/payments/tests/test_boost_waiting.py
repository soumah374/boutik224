"""Boost payé mais non applicable : attente de 30 jours, puis remboursement (BE-048)."""

import pytest
from freezegun import freeze_time

from apps.accounts import services as account_services
from apps.listings import boost_services, listing_services
from apps.referentials.tests.factories import CommuneFactory
from apps.shops import services as shop_services
from apps.shops.models import Shop

from .boost_helpers import (
    T0,
    confirm,
    day,
    deliver_paid,
    order_for,
    reload,
    reload_order,
    sweep,
)
from .helpers import published_listing

pytestmark = pytest.mark.django_db


def waiting_order(make_unavailable, days: int = 7):
    """(annonce, commande payée dont le boost n'a pas pu démarrer), à T0."""
    with freeze_time(T0):
        listing = published_listing()
        order = order_for(listing, CommuneFactory(), days)
        confirm(order)
        make_unavailable(listing)
        deliver_paid(order)
    return listing, order


def suspend(listing):
    listing_services.suspend_listing(listing.pk)


def reinstate(listing):
    listing_services.reinstate_listing(listing.pk)


def sell(listing):
    listing_services.mark_sold(listing.shop.owner, listing.pk)


def republish(listing):
    listing_services.publish_listing(listing.shop.owner, listing.pk)


def suspend_shop(listing):
    shop_services.suspend_shop(listing.shop_id)


def reinstate_shop(listing):
    shop_services.reinstate_shop(listing.shop_id)


@pytest.mark.parametrize(
    ("make_unavailable", "make_available"),
    [(suspend, reinstate), (sell, republish), (suspend_shop, reinstate_shop)],
)
def test_a_waiting_boost_starts_for_its_whole_duration(make_unavailable, make_available):
    listing, order = waiting_order(make_unavailable)
    with freeze_time(day(10)):
        sweep()
        assert reload_order(order).status == "paid"
        make_available(listing)
    with freeze_time(day(10, minutes=1)):
        sweep()

    listing = reload(listing)
    assert (listing.status, listing.boosted_until) == ("boosted", day(17, minutes=1))
    assert reload_order(order).status == "service_activated"


def test_a_boost_may_start_until_the_thirtieth_day():
    listing, order = waiting_order(suspend)

    with freeze_time(day(30, seconds=-1)):
        reinstate(listing)
        sweep()

    assert reload_order(order).status == "service_activated"


def test_after_thirty_days_the_order_is_to_be_refunded():
    listing, order = waiting_order(suspend)

    with freeze_time(day(30)):
        sweep()
        assert reload_order(order).refund_due_at == day(30)
        reinstate(listing)
        sweep()

    listing, order = reload(listing), reload_order(order)
    assert (listing.status, listing.boosted_until) == ("published", None)
    assert order.status == "paid"  # rien n'est remboursé automatiquement
    assert order.refund_due_at == day(30)


def test_the_waiting_period_is_a_setting(settings):
    settings.PAYMENT_BOOST_ACTIVATION_DAYS = 3
    _, order = waiting_order(suspend)

    with freeze_time(day(3)):
        sweep()

    assert reload_order(order).refund_due_at == day(3)


def archive(listing):
    listing_services.archive_listing(listing.shop.owner, listing.pk)


def delete(listing):
    listing_services.delete_listing(listing.shop.owner, listing.pk)


def close_shop(listing):
    Shop.objects.get(pk=listing.shop_id).transition_to(Shop.Status.CLOSED)


def delete_account(listing):
    account_services.anonymize_account(listing.shop.owner)


@pytest.mark.parametrize("remove", [archive, delete, close_shop, delete_account])
def test_a_listing_that_never_comes_back_is_refunded_without_waiting(remove):
    _, order = waiting_order(remove)

    assert reload_order(order).status == "paid"
    assert reload_order(order).refund_due_at == T0


def test_an_order_for_another_commune_is_not_lost_while_it_waits_for_the_first_boost():
    with freeze_time(T0):
        listing = published_listing()
        first = order_for(listing, CommuneFactory(), days=45)
        second = order_for(listing, CommuneFactory())
        for order in (first, second):
            confirm(order)
            deliver_paid(order)

    with freeze_time(day(31)):
        sweep()
        assert reload_order(second).refund_due_at is None
    with freeze_time(day(45)):
        listing_services.update_listing(listing.shop.owner, listing.pk, title="Toujours là")
        sweep()

    listing = reload(listing)
    assert listing.boost_commune_id == second.commune_id
    assert listing.boosted_until == day(52)
    assert reload_order(first).status == "completed"
    assert reload_order(second).status == "service_activated"


def test_orders_paid_before_the_deployment_are_not_forgotten():
    """Aucun événement ne les rejouera : la tâche périodique les reprend."""
    with freeze_time(T0):
        listing = published_listing()
        order = order_for(listing, CommuneFactory())
        confirm(order)

    with freeze_time(day(1)):
        sweep()

    assert reload(listing).boosted_until == day(8)
    assert reload_order(order).status == "service_activated"


def test_a_failing_order_does_not_stop_the_others(monkeypatch):
    with freeze_time(T0):
        listings = [published_listing() for _ in range(2)]
        orders = [order_for(listing, CommuneFactory()) for listing in listings]
        for order in orders:
            confirm(order)
    start = boost_services.start_boost

    def fail_once(listing_id, **kwargs):
        if listing_id == listings[0].pk:
            raise RuntimeError("panne")
        return start(listing_id, **kwargs)

    monkeypatch.setattr(boost_services, "start_boost", fail_once)

    with freeze_time(day(1)):
        sweep()

    assert [reload_order(order).status for order in orders] == ["paid", "service_activated"]


def test_a_paused_boost_of_another_commune_does_not_hold_the_order_forever():
    """Annonce suspendue pour de bon : la seconde commande n'attend pas le premier boost, elle
    attend l'annonce, et l'échéance de 30 jours s'applique."""
    with freeze_time(T0):
        listing = published_listing()
        first = order_for(listing, CommuneFactory())
        second = order_for(listing, CommuneFactory())
        confirm(first)
        deliver_paid(first)
        suspend(listing)
        confirm(second)
        deliver_paid(second)

    with freeze_time(day(31)):
        sweep()

    assert reload_order(second).refund_due_at == day(31)
    assert reload_order(first).status == "service_activated"
