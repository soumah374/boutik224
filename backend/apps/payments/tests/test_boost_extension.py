"""Second boost : prolongation dans la même commune, refus ou attente ailleurs (BE-048)."""

import pytest
from freezegun import freeze_time

from apps.referentials.tests.factories import CommuneFactory

from .boost_helpers import T0, boosted, confirm, day, deliver_paid, order_for, reload, reload_order
from .helpers import boost_request, post_order, published_listing

pytestmark = pytest.mark.django_db


def test_a_second_boost_in_the_same_commune_extends_the_running_one():
    zone = CommuneFactory()
    with freeze_time(T0):
        listing, _ = boosted(zone)
    with freeze_time(day(2)):
        order = order_for(listing, zone)
        confirm(order)
        deliver_paid(order)

    listing = reload(listing)
    assert listing.status == "boosted"
    assert listing.boosted_until == day(14)
    assert reload_order(order).status == "service_activated"


def test_another_commune_is_refused_while_a_boost_runs(api_client):
    zone = CommuneFactory(code="kaloum")
    listing, _ = boosted(zone)
    api_client.force_authenticate(listing.shop.owner)

    response = post_order(api_client, boost_request(listing, CommuneFactory()))

    assert response.status_code == 409
    assert response.json()["code"] == "boost_zone_conflict"
    assert response.json()["details"] == {"commune": "kaloum"}
    assert post_order(api_client, boost_request(listing, zone)).status_code == 201


def test_another_commune_is_accepted_once_the_boost_is_over(api_client):
    with freeze_time(T0):
        listing, _ = boosted()
    with freeze_time(day(7)):
        api_client.force_authenticate(listing.shop.owner)

        response = post_order(api_client, boost_request(listing, CommuneFactory()))

    assert response.status_code == 201


def test_a_crossed_order_for_another_commune_waits_for_the_first_boost():
    first_zone, second_zone = CommuneFactory(), CommuneFactory()
    with freeze_time(T0):
        listing = published_listing()
        first, second = order_for(listing, first_zone), order_for(listing, second_zone)
        for order in (first, second):
            confirm(order)
            deliver_paid(order)

    listing = reload(listing)
    assert (listing.boost_commune_id, listing.boosted_until) == (first_zone.pk, day(7))
    assert reload_order(second).status == "paid"
