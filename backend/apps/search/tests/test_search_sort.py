"""BE-030 : tris et annonces boostées (F-32)."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone
from freezegun import freeze_time

from apps.listings.models import Listing

from .helpers import LAT, LNG, commune, ids, publish, quartier, search, shop

pytestmark = pytest.mark.django_db

HERE = {"lat": LAT, "lng": LNG}


def test_distance_sort_is_the_default_with_a_position(api_client):
    far = publish(shop=shop(north=0.03))
    near = publish(shop=shop(north=0.001))
    unknown = publish(shop=shop(quartier=quartier(commune("x"), north=None)))
    middle = publish(shop=shop(north=0.01))

    assert ids(api_client, **HERE) == [near.pk, middle.pk, far.pk, unknown.pk]


def test_distance_is_rounded_to_100_metres(api_client):
    publish(shop=shop(north=0.0057))  # environ 634 m

    (item,) = search(api_client, **HERE).json()["results"]

    assert item["distance_m"] == 600


def test_position_cannot_be_refined_within_a_rounding_step(api_client):
    """Deux vitrines dans la même tranche de 100 m ne se distinguent ni par l'ordre ni par le
    rayon : une série de requêtes n'apprend rien de plus que la distance arrondie."""
    closer = publish(shop=shop(north=0.00555))  # environ 617 m
    further = publish(shop=shop(north=0.0058))  # environ 645 m

    assert ids(api_client, sort="distance", **HERE) == [further.pk, closer.pk]
    assert set(ids(api_client, radius_km="0.6", **HERE)) == {closer.pk, further.pk}
    assert ids(api_client, radius_km="0.59", **HERE) == []


def test_recent_sort_is_the_default_without_a_position(api_client):
    old = publish(age_days=10)
    new = publish()
    middle = publish(age_days=5)

    assert ids(api_client) == [new.pk, middle.pk, old.pk]
    assert ids(api_client, sort="recent", **HERE) == [new.pk, middle.pk, old.pk]


def test_rating_sort_puts_shops_without_reviews_last(api_client):
    unrated = publish()
    trusted = publish(shop=shop(rating=(Decimal("4.50"), 30)))
    good = publish(shop=shop(rating=(Decimal("4.50"), 2)))
    best = publish(shop=shop(rating=(Decimal("4.90"), 1)))

    assert ids(api_client, sort="rating") == [best.pk, trusted.pk, good.pk, unrated.pk]


def test_price_sorts_put_on_quote_last(api_client):
    quote = publish(kind="service", price=None, category=None)
    cheap = publish(price=1_000)
    costly = publish(price=9_000_000)

    assert ids(api_client, sort="price_asc") == [cheap.pk, costly.pk, quote.pk]
    assert ids(api_client, sort="price_desc") == [costly.pk, cheap.pk, quote.pk]


def test_boosted_listing_leads_when_its_commune_is_filtered(api_client):
    kaloum = commune("kaloum")
    place = quartier(kaloum)
    boosted = publish(age_days=30, boosted_in=kaloum, shop=shop(quartier=place), price=9_000)
    recent = publish(shop=shop(quartier=place), price=1_000)

    response = search(api_client, commune="kaloum")

    assert [r["id"] for r in response.json()["results"]] == [boosted.pk, recent.pk]
    assert [r["is_boosted"] for r in response.json()["results"]] == [True, False]
    assert ids(api_client, commune="kaloum", sort="price_asc") == [boosted.pk, recent.pk]


def test_boost_follows_the_commune_nearest_to_the_position(api_client):
    kaloum, ratoma = commune("kaloum"), commune("ratoma", north=0.2)
    near = publish(shop=shop(north=0.001))
    boosted = publish(boosted_in=kaloum, shop=shop(north=0.02))
    elsewhere = publish(boosted_in=ratoma, shop=shop(north=0.01))

    assert ids(api_client, **HERE) == [boosted.pk, near.pk, elsewhere.pk]


def test_commune_filter_prevails_over_the_position_for_the_boost_zone(api_client):
    kaloum, ratoma = commune("kaloum"), commune("ratoma", north=0.2)
    place = quartier(ratoma, north=0.2)
    old = publish(age_days=9, boosted_in=kaloum, shop=shop(quartier=place))
    boosted = publish(age_days=5, boosted_in=ratoma, shop=shop(quartier=place))
    recent = publish(shop=shop(quartier=place))

    found = ids(api_client, commune="ratoma", sort="recent", **HERE)

    assert found == [boosted.pk, recent.pk, old.pk]


def test_boost_is_ignored_without_a_zone_or_once_over(api_client):
    kaloum = commune("kaloum")
    place = quartier(kaloum)
    boosted = publish(age_days=30, boosted_in=kaloum, shop=shop(quartier=place))
    recent = publish(shop=shop(quartier=place))

    assert ids(api_client) == [recent.pk, boosted.pk]
    with freeze_time(timezone.now() + timedelta(days=8)):
        assert ids(api_client, commune="kaloum") == [recent.pk, boosted.pk]
    Listing.objects.filter(pk=boosted.pk).update(boosted_until=timezone.now())
    assert ids(api_client, commune="kaloum") == [recent.pk, boosted.pk]
