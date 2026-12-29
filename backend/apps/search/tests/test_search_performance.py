"""BE-030 : requêtes bornées et index utilisé (mesure sur 100 000 annonces au handoff)."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.listings.models import Listing
from apps.listings.tests.factories import ReadyMediaFactory

from .helpers import LAT, LNG, commune, publish, quartier, search, shop

pytestmark = pytest.mark.django_db


def _listing_with_photo(place):
    listing = publish(title="Sac en cuir", shop=shop(quartier=place, north=0.001))
    media = ReadyMediaFactory(owner=listing.shop.owner)
    listing.photos.create(media_id=media.pk, position=0)
    return listing


def _count(client, **params) -> int:
    with CaptureQueriesContext(connection) as queries:
        assert search(client, **params).status_code == 200
    return len(queries)


def test_query_count_does_not_depend_on_the_number_of_results(api_client):
    place = quartier(commune("kaloum"))
    params = {"q": "sac cuir", "commune": "kaloum", "lat": LAT, "lng": LNG}
    _listing_with_photo(place)
    one = _count(api_client, **params)

    for _ in range(4):
        _listing_with_photo(place)

    assert _count(api_client, **params) == one
    assert one <= 15


def test_cards_carry_the_first_ready_photo(api_client):
    listing = _listing_with_photo(quartier(commune("kaloum")))
    listing.photos.create(media_id=ReadyMediaFactory(owner=listing.shop.owner).pk, position=1)

    (item,) = search(api_client).json()["results"]

    assert set(item["images"]) == {"200", "600", "1200"}
    assert str(listing.photos.first().media_id) in item["images"]["200"]["url"]


def test_text_search_uses_the_full_text_index(api_client):
    """Sur un volume suffisant, le mot rare est cherché par l'index GIN, avec la requête même
    de l'API. Données insérées en masse, sans passer par la machine d'états."""
    current = shop(quartier=quartier(commune("kaloum")))
    titles = ["Sac en cuir"] + [f"Robe {n}" for n in range(3000)]
    Listing.objects.bulk_create(
        Listing(shop=current, kind="product", title=title, price=1, status="published")
        for title in titles
    )
    with connection.cursor() as cursor:
        cursor.execute("ANALYZE listings_listing, shops_shop")
    with CaptureQueriesContext(connection) as queries:
        assert len(search(api_client, q="sac").json()["results"]) == 1
    (sql,) = [q["sql"] for q in queries.captured_queries if '"search_rank"' in q["sql"]]
    with connection.cursor() as cursor:
        cursor.execute(f"EXPLAIN {sql}")
        plan = "\n".join(row[0] for row in cursor.fetchall())

    assert "listing_search_idx" in plan, plan


def test_a_repeated_word_costs_no_more_than_once(api_client):
    _listing_with_photo(quartier(commune("kaloum")))

    assert _count(api_client, q="sac Sac SAC sac") == _count(api_client, q="sac")
