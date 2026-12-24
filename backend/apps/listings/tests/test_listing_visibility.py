"""Visibilité (BE-024) : publique seulement publiée ou boostée dans une vitrine active ; listes
paginées par curseur, sans N+1."""

import pytest

from apps.accounts.tests.factories import ProUserFactory
from apps.shops import services as shop_services
from apps.shops.models import Shop
from apps.shops.tests.factories import ActiveShopFactory

from .helpers import client_for
from .listing_helpers import (
    LISTINGS_URL,
    force_status,
    listing_url,
    media,
    payload,
    shop_listings_url,
)

pytestmark = pytest.mark.django_db

MINE_URL = f"{LISTINGS_URL}mine/"
PUBLIC_STATES = ("published", "boosted")
STATES = (
    "draft",
    "processing",
    "published",
    "boosted",
    "suspended",
    "sold",
    "expired",
    "archived",
)


@pytest.fixture
def shop(s3):
    return ActiveShopFactory()


@pytest.fixture
def client(shop):
    return client_for(shop.owner)


@pytest.fixture
def anonymous():
    return client_for(None)


def make(shop, state: str = "published", photos: int = 1) -> int:
    body = payload(photos=[str(media(shop.owner).pk) for _ in range(photos)])
    listing_id = client_for(shop.owner).post(LISTINGS_URL, body, format="json").json()["id"]
    force_status(listing_id, state)
    return listing_id


def listed(response) -> list[int]:
    assert response.status_code == 200, response.json()
    return [item["id"] for item in response.json()["results"]]


@pytest.mark.parametrize("state", STATES)
def test_the_public_sees_published_and_boosted_only(shop, anonymous, state):
    listing_id = make(shop, state)
    third_party = client_for(ActiveShopFactory().owner)
    expected = 200 if state in PUBLIC_STATES else 404

    assert anonymous.get(listing_url(listing_id)).status_code == expected
    assert third_party.get(listing_url(listing_id)).status_code == expected
    assert listed(anonymous.get(shop_listings_url(shop.pk))) == (
        [listing_id] if state in PUBLIC_STATES else []
    )


def test_the_public_detail_gives_the_images_and_the_shop(shop, anonymous):
    listing_id = make(shop)

    body = anonymous.get(listing_url(listing_id)).json()

    image = body["photos"][0]["images"]["1200"]
    assert (image["width"], image["height"]) == (1200, 900)
    assert image["url"].startswith("https://media.boutik224.test/media/")
    assert body["shop"]["name"] == shop.name
    assert set(body["shop"]) == {"id", "name", "quartier", "commune", "trades"}
    assert body["publication_error"] is None


@pytest.mark.parametrize("shop_state", ["registered", "phone_verified", "suspended", "closed"])
def test_a_listing_is_hidden_with_its_shop(shop, anonymous, client, shop_state):
    listing_id = make(shop)
    Shop.objects.filter(pk=shop.pk).update(status=shop_state)

    assert anonymous.get(listing_url(listing_id)).status_code == 404
    assert anonymous.get(shop_listings_url(shop.pk)).status_code == 404
    assert client.get(listing_url(listing_id)).status_code == 200


def test_the_owner_previews_the_listings_of_a_hidden_shop(shop, client):
    listing_id = make(shop)
    shop_services.suspend_shop(shop.pk)

    assert listed(client.get(shop_listings_url(shop.pk))) == [listing_id]


def test_an_unknown_shop_is_not_found(anonymous):
    assert anonymous.get(shop_listings_url(987_654)).status_code == 404


def test_the_shop_listings_are_paged_by_cursor_newest_first(shop, anonymous):
    created = [make(shop, photos=0) for _ in range(3)]
    make(ActiveShopFactory())

    first = anonymous.get(shop_listings_url(shop.pk), {"limit": 2})
    second = anonymous.get(first.json()["next"])

    assert listed(first) + listed(second) == created[::-1]
    assert second.json()["next"] is None


def test_my_listings_show_every_state_but_deleted(shop, client):
    by_state = {state: make(shop, state, photos=0) for state in STATES}
    deleted = make(shop, photos=0)
    client.delete(listing_url(deleted))
    make(ActiveShopFactory())

    assert listed(client.get(MINE_URL)) == list(by_state.values())[::-1]
    assert listed(client.get(MINE_URL, {"status": "sold"})) == [by_state["sold"]]
    refused = client.get(MINE_URL, {"status": "inconnu"})
    assert refused.status_code == 400
    assert "status" in refused.json()["details"]


def test_my_listings_need_an_account_and_are_empty_without_a_shop(s3, anonymous):
    assert anonymous.get(MINE_URL).status_code == 401
    assert listed(client_for(ProUserFactory(verified=True)).get(MINE_URL)) == []


@pytest.mark.parametrize("url", ["shop", "mine"])
def test_lists_cost_the_same_whatever_their_size(shop, client, url, django_assert_num_queries):
    address = shop_listings_url(shop.pk) if url == "shop" else MINE_URL
    make(shop, photos=1)
    with django_assert_num_queries(8 if url == "shop" else 6) as captured:
        client.get(address)
    for _ in range(3):
        make(shop, photos=5)

    with django_assert_num_queries(len(captured.captured_queries)):
        assert len(listed(client.get(address))) == 4
