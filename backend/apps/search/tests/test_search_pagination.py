"""BE-030 : pagination par curseur de chaque tri, sans doublon ni trou."""

import base64
import json
from datetime import timedelta
from decimal import Decimal
from urllib.parse import parse_qs, urlsplit

import pytest
from django.utils import timezone
from freezegun import freeze_time

from apps.listings.models import Listing

from .helpers import LAT, LNG, commune, ids, publish, quartier, search, shop

pytestmark = pytest.mark.django_db

SORTS = ["distance", "rating", "recent", "price_asc", "price_desc"]


@pytest.fixture
def dataset() -> list[int]:
    """Égalités et valeurs absentes pour chaque tri, avec deux annonces boostées."""
    kaloum = commune("kaloum")
    place, nowhere = quartier(kaloum), quartier(kaloum, north=None)
    rated = shop(quartier=place, north=0.001, rating=(Decimal("4.00"), 3))
    twin = shop(quartier=place, north=0.001, rating=(Decimal("4.00"), 3))
    unplaced = shop(quartier=nowhere)
    listings = []
    for current in (rated, twin, unplaced):
        listings.append(publish(shop=current, price=1_000))
        listings.append(publish(shop=current, price=1_000))
        listings.append(publish(shop=current, kind="service", price=None, category=None))
    listings.append(publish(shop=unplaced, boosted_in=kaloum))
    listings.append(publish(shop=rated, boosted_in=kaloum, price=5_000))
    # Même date de publication pour une partie : égalité du tri « recent ».
    same = [item.pk for item in listings[:5]]
    Listing.objects.filter(pk__in=same).update(published_at=timezone.now() - timedelta(days=1))
    return [item.pk for item in listings]


def walk(client, **params) -> list[int]:
    seen: list[int] = []
    while True:
        response = search(client, **params)
        assert response.status_code == 200, response.content
        body = response.json()
        seen += [item["id"] for item in body["results"]]
        assert len(seen) <= 50, "la pagination boucle"
        if body["next"] is None:
            return seen
        params = {k: v[0] for k, v in parse_qs(urlsplit(body["next"]).query).items()}


@pytest.mark.parametrize("sort", SORTS)
@pytest.mark.parametrize("limit", [1, 3])
def test_pages_follow_the_full_order(api_client, dataset, sort, limit):
    params = {"sort": sort, "commune": "kaloum", "lat": LAT, "lng": LNG}
    full = ids(api_client, limit=100, **params)

    paged = walk(api_client, limit=limit, **params)

    assert sorted(full) == sorted(dataset)
    assert paged == full


def test_boost_that_ends_between_two_pages_does_not_move_items(api_client, dataset):
    params = {"commune": "kaloum", "limit": 1}
    with freeze_time(timezone.now()) as clock:
        first = search(api_client, **params).json()
        Listing.objects.filter(pk__in=dataset).filter(boost_commune__isnull=False).update(
            boosted_until=timezone.now() + timedelta(seconds=30)
        )
        clock.tick(timedelta(minutes=5))
        query = parse_qs(urlsplit(first["next"]).query)
        rest = walk(api_client, **{k: v[0] for k, v in query.items()})

    assert sorted([first["results"][0]["id"], *rest]) == sorted(dataset)


def test_page_size_is_capped(api_client, dataset):
    assert len(ids(api_client, limit=10_000)) == len(dataset)
    assert len(ids(api_client, limit="abc")) == len(dataset)  # défaut : 20
    assert len(ids(api_client, limit=2)) == 2


def _cursor(payload: object) -> str:
    return base64.urlsafe_b64encode(json.dumps(payload).encode()).decode()


@pytest.mark.parametrize(
    "cursor",
    [
        "pas-un-curseur",
        "\x00",
        "é" * 10,
        "A" * 5000,
        _cursor({"a": 1}),
        _cursor([1, 2, 3]),
        _cursor(["recent", "x", 0, 1, 1]),
        _cursor(["recent", 2**80, 0, 1, 1]),
        _cursor(["recent", 1, 0, 2**80, 1]),
        _cursor(["recent", 10**15, 0, 1, 1]),
        _cursor(["recent", 1, True, 1, 1]),
        base64.urlsafe_b64encode(b"[" * 3000).decode(),
    ],
)
def test_unreadable_cursor_is_a_404(api_client, cursor):
    publish()

    response = search(api_client, cursor=cursor)

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_cursor_of_another_sort_is_refused(api_client):
    publish()
    publish()
    link = search(api_client, limit=1).json()["next"]
    cursor = parse_qs(urlsplit(link).query)["cursor"][0]

    response = search(api_client, cursor=cursor, sort="price_asc")

    assert response.status_code == 404
