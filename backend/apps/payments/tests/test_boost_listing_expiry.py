"""Échéance des 60 jours pendant un boost payé (BE-048, BE-025)."""

from datetime import datetime

import pytest
from freezegun import freeze_time

from apps.listings import listing_services, tasks
from apps.referentials.tests.factories import CommuneFactory
from apps.shops import services as shop_services

from .boost_helpers import T0, confirm, day, deliver_paid, order_for, reload, sweep
from .helpers import published_listing

pytestmark = pytest.mark.django_db


@pytest.fixture
def listing():
    """Publiée à T0, boostée 7 jours au 58e jour : l'échéance tombe pendant le boost."""
    with freeze_time(T0):
        item = published_listing()
    with freeze_time(day(58)):
        order = order_for(item, CommuneFactory())
        confirm(order)
        deliver_paid(order)
    return item


def expiry_shown(api_client, item, moment):
    with freeze_time(moment):
        api_client.force_authenticate(item.shop.owner)
        value = api_client.get(f"/api/v1/listings/{item.pk}/").json()["expires_at"]
    return None if value is None else datetime.fromisoformat(value)


def test_a_boosted_listing_does_not_expire_before_the_end_of_its_boost(listing, api_client):
    assert expiry_shown(api_client, listing, day(59)) == day(65)

    with freeze_time(day(61)):
        tasks.apply_listing_lifecycle()
    assert reload(listing).status == "boosted"

    with freeze_time(day(65)):
        sweep()
        tasks.apply_listing_lifecycle()
    assert reload(listing).status == "expired"


def test_a_resumable_boost_also_defers_the_expiry(listing):
    """Vendue puis remise en vente : la remise en vente repousse de toute façon l'échéance."""
    with freeze_time(day(59)):
        listing_services.mark_sold(listing.shop.owner, listing.pk)
    with freeze_time(day(61)):
        listing_services.publish_listing(listing.shop.owner, listing.pk)

    assert reload(listing).status == "boosted"


def test_the_date_shown_follows_the_usual_delay_once_it_is_later(listing, api_client):
    with freeze_time(day(59)):
        listing_services.update_listing(listing.shop.owner, listing.pk, title="Mis à jour")

    assert expiry_shown(api_client, listing, day(59)) == day(119)


def test_a_boost_paused_by_a_suspension_still_protects_after_it(listing):
    with freeze_time(day(59)):
        listing_services.suspend_listing(listing.pk)
    with freeze_time(day(90)):
        listing_services.reinstate_listing(listing.pk)
        tasks.apply_listing_lifecycle()
    assert reload(listing).status == "boosted"

    with freeze_time(day(96)):
        sweep()
        tasks.apply_listing_lifecycle()
    assert reload(listing).status == "expired"


def test_a_paused_boost_protects_until_its_clock_restarts(listing):
    """Vitrine rétablie, compteur pas encore relancé par la tâche, fin d'origine dépassée."""
    with freeze_time(day(59)):
        shop_services.suspend_shop(listing.shop_id)
        sweep()
    with freeze_time(day(70)):
        shop_services.reinstate_shop(listing.shop_id)
        tasks.apply_listing_lifecycle()

    assert reload(listing).status == "boosted"
