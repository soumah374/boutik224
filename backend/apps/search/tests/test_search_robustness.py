"""BE-030 : entrées hostiles, confidentialité, comptes supprimés."""

import pytest

from apps.accounts.models import User
from apps.core.tests.log_helpers import without_noise
from apps.listings.models import Actor, Listing
from apps.shops import services as shop_services

from .helpers import LAT, LNG, ids, publish, search, shop

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    "params",
    [
        {"q": "sac\x00"},
        {"q": "a" * 101},
        {"category": "\x00"},
        {"trade": "x" * 500},
        {"commune": "a\x00b"},
        {"kind": "autre"},
        {"sort": "id; DROP TABLE"},
        {"lat": "nan", "lng": LNG},
        {"lat": LAT, "lng": "inf"},
        {"lat": "-Infinity", "lng": LNG},
        {"lat": 91, "lng": LNG},
        {"lat": LAT, "lng": 181},
        {"lat": "abc", "lng": LNG},
        {"lat": LAT},
        {"lng": LNG},
        {"lat": LAT, "lng": LNG, "radius_km": "nan"},
        {"lat": LAT, "lng": LNG, "radius_km": "inf"},
        {"lat": LAT, "lng": LNG, "radius_km": 0},
        {"lat": LAT, "lng": LNG, "radius_km": -1},
        {"lat": LAT, "lng": LNG, "radius_km": 101},
        {"radius_km": 5},
        {"sort": "distance"},
    ],
)
def test_invalid_parameters_are_a_400(api_client, params):
    publish()

    response = search(api_client, **params)

    assert response.status_code == 400, response.content
    assert response.json()["code"] == "validation_error"


@pytest.mark.parametrize(
    "query",
    ["sac & !cuir", "sac | ( cuir", "sac:*", "<->", "\\", "%_", "😀", "a b c d e f g h i j k l m"],
)
def test_search_syntax_is_never_interpreted(api_client, query):
    publish(title="Sac en cuir")

    assert search(api_client, q=query).status_code == 200


def test_operators_in_the_query_are_plain_words(api_client):
    found = publish(title="Sac en cuir")

    assert ids(api_client, q="sac & !cuir") == [found.pk]


def test_exact_coordinates_are_never_returned(api_client):
    publish(shop=shop(north=0.000123))

    # `published_at` porte des microsecondes (« …:09.500123Z ») : les dates sont retirées.
    content = without_noise(search(api_client, lat=LAT, lng=LNG).content.decode())

    assert "location" not in content
    assert "9.500123" not in content
    assert "-13.7" not in content


def test_erased_account_leaves_nothing_searchable(api_client):
    listing = publish(title="Sac indigo", shop=shop(name="Atelier Indigo"))
    owner = User.objects.get(shop__pk=listing.shop_id)

    shop_services.erase_owner_shop(owner.pk)
    Listing.erase_many([listing.pk], Actor.OWNER)

    assert ids(api_client, q="indigo") == []
    vectors = Listing.objects.filter(pk=listing.pk).values_list("search_vector", flat=True)
    assert list(vectors) == [""]
