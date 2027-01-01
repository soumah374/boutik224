"""BE-076 : ordre (nom exact, début, mots, ressemblance) et pagination par curseur."""

import base64
import json

import pytest
from django.utils import timezone

from apps.shops.models import Shop

from .helpers import URL as LISTINGS_URL
from .shop_helpers import URL, all_pages, named, names, search

pytestmark = pytest.mark.django_db


def test_exact_name_then_start_then_words_then_likeness(api_client):
    for name in (
        "Atelier Mamadu",  # faute : ressemblance
        "Couture Mamadou",  # mot
        "Mamadou et Frères",  # début
        "Mamadou",  # exact
    ):
        named(name)

    assert names(api_client, q="mamadou") == [
        "Mamadou",
        "Mamadou et Frères",
        "Couture Mamadou",
        "Atelier Mamadu",
    ]


def test_a_leading_article_does_not_push_a_shop_down(api_client):
    named("Fatou Couture Express")
    named("Salon Fatou")
    named("Chez Fatou")

    assert names(api_client, q="fatou") == ["Chez Fatou", "Fatou Couture Express", "Salon Fatou"]


def test_the_name_typed_in_full_comes_before_the_one_without_article(api_client):
    named("Fatou")
    named("Chez Fatou")

    assert names(api_client, q="chez fatou") == ["Chez Fatou", "Fatou"]
    assert names(api_client, q="fatou") == ["Fatou", "Chez Fatou"]


def test_identical_names_are_always_in_the_same_order(api_client):
    created = [named("Chez Fatou").pk for _ in range(5)]

    response = search(api_client, q="chez fatou")

    assert [item["id"] for item in response.json()["results"]] == created[::-1]


@pytest.mark.parametrize("params", [{"q": "fatou"}, {"q": "chez fatou"}, {}])
def test_pages_have_neither_gap_nor_repeat(api_client, params):
    expected = ["Chez Fatou", "Chez Fatou", "Fatou Couture", "Salon Fatou", "Salon Fatoum"]
    for name in expected:
        named(name)

    whole = names(api_client, **params)

    assert all_pages(api_client, limit=2, **params) == whole
    assert sorted(whole) == sorted(expected)


def test_changes_between_two_pages_cause_neither_gap_nor_repeat(api_client):
    shops = [named(f"Fatou {letter}") for letter in ("Aaaa", "Bbbb", "Cccc", "Dddd")]
    first = search(api_client, q="fatou", limit=2).json()
    seen = [item["id"] for item in first["results"]]
    named("Fatou")  # avant la page déjà lue
    Shop.objects.get(pk=seen[0]).transition_to(Shop.Status.SUSPENDED)

    second = api_client.get(first["next"]).json()

    rest = [item["id"] for item in second["results"]]
    assert sorted(seen + rest) == sorted(shop.pk for shop in shops)


def test_page_size_follows_the_other_lists(api_client):
    for n in range(22):
        named(f"Fatou {n}")

    assert len(names(api_client)) == 20
    assert len(names(api_client, limit="abc")) == 20
    assert len(names(api_client, limit=500)) == 22


def _forged(payload) -> str:
    return base64.urlsafe_b64encode(json.dumps(payload).encode()).decode()


@pytest.mark.parametrize(
    "cursor",
    [
        "n'importe quoi",
        _forged(["recent", 0, 0, 0, 0]),
        _forged(["shops:recent", 0, 0, 0, 0]),  # périmé
        _forged(["shops:recent", "x", 0, 0, 0]),
        "A" * 500,
    ],
)
def test_a_forged_cursor_is_not_found(api_client, cursor):
    response = search(api_client, cursor=cursor)

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_a_cursor_serves_only_the_list_it_comes_from(api_client):
    named("Fatou")
    named("Fatou deux")
    cursor = search(api_client, limit=1).json()["next"].split("cursor=")[1].split("&")[0]
    stamp = int(timezone.now().timestamp() * 1_000_000)

    assert api_client.get(URL, {"q": "fatou", "cursor": cursor}).status_code == 404
    assert api_client.get(LISTINGS_URL, {"cursor": cursor}).status_code == 404
    assert api_client.get(URL, {"cursor": _forged(["recent", stamp, 0, 0, 1])}).status_code == 404
