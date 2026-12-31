"""Boost et vie de l'annonce : suspension (temps rendu), vente, archivage, suppression (BE-048)."""

import pytest
from freezegun import freeze_time

from apps.accounts.models import User
from apps.listings import boost_services, listing_services
from apps.referentials.tests.factories import CommuneFactory
from apps.shops import services as shop_services

from .boost_helpers import (
    T0,
    boosted,
    confirm,
    day,
    deliver_paid,
    order_for,
    reload,
    reload_order,
    sweep,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def running():
    """(annonce, commande) : boost de 7 jours commencé à T0."""
    with freeze_time(T0):
        return boosted()


def at(moment, *actions):
    """Les actions, puis un passage des tâches, à la date donnée."""
    with freeze_time(moment):
        for action in actions:
            action()
        sweep()


def test_the_time_left_is_given_back_after_a_moderation(running):
    listing, order = running
    with freeze_time(day(2)):
        listing_services.suspend_listing(listing.pk)
    at(day(10))
    assert reload_order(order).status == "service_activated"

    with freeze_time(day(10)):
        reinstated = listing_services.reinstate_listing(listing.pk)

    assert reinstated.status == "boosted"
    assert reload(listing).boosted_until == day(15)


def _suspend_shop(listing):
    return (
        lambda: shop_services.suspend_shop(listing.shop_id),
        lambda: shop_services.reinstate_shop(listing.shop_id),
    )


def _disable_account(listing):
    accounts = User.objects.filter(pk=listing.shop.owner_id)
    return (
        lambda: accounts.update(is_active=False),
        lambda: accounts.update(is_active=True),
    )


@pytest.mark.parametrize("hide", [_suspend_shop, _disable_account])
def test_the_clock_stops_while_the_shop_is_hidden(running, hide):
    listing, order = running
    off, on = hide(listing)
    at(day(2), off)
    at(day(20))
    assert reload_order(order).status == "service_activated"

    at(day(20, minutes=1), on)

    listing = reload(listing)
    assert listing.status == "boosted"
    assert listing.boosted_until == day(25, minutes=1)


def test_the_clock_waits_for_both_the_listing_and_the_shop(running):
    listing, _ = running
    at(day(2), lambda: shop_services.suspend_shop(listing.shop_id))
    at(day(3), lambda: listing_services.suspend_listing(listing.pk))
    at(day(8), lambda: shop_services.reinstate_shop(listing.shop_id))
    assert reload(listing).status == "suspended"

    at(day(9), lambda: listing_services.reinstate_listing(listing.pk))

    listing = reload(listing)
    assert (listing.status, listing.boosted_until) == ("boosted", day(14))


def test_a_listing_reinstated_in_a_suspended_shop_stays_paused(running):
    listing, _ = running
    at(day(2), lambda: listing_services.suspend_listing(listing.pk))
    at(day(3), lambda: shop_services.suspend_shop(listing.shop_id))
    at(day(4), lambda: listing_services.reinstate_listing(listing.pk))
    assert reload(listing).status == "published"

    at(day(9), lambda: shop_services.reinstate_shop(listing.shop_id))

    listing = reload(listing)
    assert (listing.status, listing.boosted_until) == ("boosted", day(14))


def test_another_commune_is_still_refused_while_the_boost_is_paused(running):
    listing, _ = running
    at(day(2), lambda: shop_services.suspend_shop(listing.shop_id))

    with freeze_time(day(30)):
        current = boost_services.current_boost(listing.pk)

    assert current is not None and current.ends_at == day(35)


def sell(listing):
    listing_services.mark_sold(listing.shop.owner, listing.pk)


def republish(listing):
    listing_services.publish_listing(listing.shop.owner, listing.pk)


def test_a_listing_sold_then_republished_resumes_until_the_planned_end(running):
    listing, order = running
    at(day(2), lambda: sell(listing))
    assert reload_order(order).status == "service_activated"

    at(day(4), lambda: republish(listing))

    listing = reload(listing)
    assert (listing.status, listing.boosted_until) == ("boosted", day(7))


def test_a_listing_sold_beyond_the_end_has_lost_its_boost(running):
    listing, order = running
    at(day(2), lambda: sell(listing))
    at(day(7))
    assert reload_order(order).status == "completed"

    at(day(8), lambda: republish(listing))

    assert reload(listing).status == "published"
    assert reload_order(order).refund_due_at is None


def test_selling_a_paused_listing_restarts_the_planned_end(running):
    listing, _ = running
    at(day(2), lambda: shop_services.suspend_shop(listing.shop_id))

    at(day(10), lambda: sell(listing))

    assert reload(listing).boosted_until == day(15)


def archive(listing):
    listing_services.archive_listing(listing.shop.owner, listing.pk)


def delete(listing):
    listing_services.delete_listing(listing.shop.owner, listing.pk)


@pytest.mark.parametrize("remove", [archive, delete])
def test_an_archived_or_deleted_listing_loses_its_boost(running, remove):
    listing, order = running

    at(day(2), lambda: remove(listing))

    listing = reload(listing)
    assert (listing.boosted_until, listing.boost_commune_id) == (None, None)
    order = reload_order(order)
    assert (order.status, order.refund_due_at) == ("completed", None)


def test_a_boost_of_another_commune_may_follow_a_lost_one(running):
    listing, _ = running
    at(day(2), lambda: sell(listing))
    at(day(8), lambda: republish(listing))

    with freeze_time(day(8)):
        order = order_for(listing, CommuneFactory())
        confirm(order)
        deliver_paid(order)

    assert reload(listing).boost_commune_id == order.commune_id


@pytest.mark.parametrize("remove", [archive, delete])
def test_an_extension_not_yet_served_is_lost_with_the_boost(running, remove):
    """Décision 3 : « perdu, sans remboursement », prolongation déjà ajoutée comprise."""
    listing, first = running
    with freeze_time(T0):
        second = order_for(listing, listing.boost_commune)
        confirm(second)
        deliver_paid(second)
    assert reload(listing).boosted_until == day(14)

    at(day(1), lambda: remove(listing))

    assert reload(listing).boosted_until is None
    for order in (reload_order(first), reload_order(second)):
        assert (order.status, order.refund_due_at) == ("completed", None)
