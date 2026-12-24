"""Création, lecture et modification d'une annonce (BE-024)."""

import pytest

from apps.accounts import services as account_services
from apps.accounts.tests.factories import ProUserFactory, UserFactory
from apps.listings.models import Listing
from apps.referentials.tests.factories import CategoryFactory
from apps.shops.models import Shop
from apps.shops.tests.factories import ActiveShopFactory, ShopFactory

from .helpers import client_for
from .listing_helpers import LISTINGS_URL, listing_url, payload

pytestmark = pytest.mark.django_db


@pytest.fixture
def shop():
    return ActiveShopFactory()


@pytest.fixture
def client(shop):
    return client_for(shop.owner)


def create(client, **overrides):
    return client.post(LISTINGS_URL, payload(**overrides), format="json")


def test_the_owner_creates_a_draft(shop, client):
    response = create(client, category=CategoryFactory(code="vetements").code)

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "draft"
    assert body["publication_error"] is None
    assert body["published_at"] is None
    assert body["photos"] == []
    assert body["price"] == 150_000
    assert body["stock"] == 3
    assert body["category"]["code"] == "vetements"
    assert body["shop"]["id"] == shop.pk
    assert body["shop"]["quartier"]["code"] == shop.quartier.code
    assert Listing.objects.get(pk=body["id"]).shop_id == shop.pk


def test_a_service_may_have_no_price_no_category_and_no_stock(client):
    response = client.post(LISTINGS_URL, {"kind": "service", "title": "Coiffure"}, format="json")

    assert response.status_code == 201
    body = response.json()
    assert (body["price"], body["category"], body["stock"]) == (None, None, None)


@pytest.mark.parametrize("price", [-1, 0, 10_000_000_001, "150000", 1500.5, 1500.0, True, None])
def test_an_invalid_price_is_refused(client, price):
    response = create(client, price=price)

    assert response.status_code == 400
    assert response.json()["code"] == "validation_error"
    assert "price" in response.json()["details"]
    assert not Listing.objects.exists()


@pytest.mark.parametrize("price", [1, 10_000_000_000])
def test_the_price_bounds_are_accepted(client, price):
    assert create(client, price=price).json()["price"] == price


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"kind": "rental"}, "kind"),
        ({"title": ""}, "title"),
        ({"title": "\u200b \u3164"}, "title"),
        ({"title": "x" * 101}, "title"),
        ({"title": "a\x00b"}, "title"),
        ({"description": "x" * 2001}, "description"),
        ({"category": "inconnue"}, "category"),
        ({"category": None}, "category"),
        ({"stock": -1}, "stock"),
        ({"stock": 1_000_001}, "stock"),
        ({"kind": "service", "stock": 2}, "stock"),
        ({"status": "published"}, "status"),
        ({"shop": 1}, "shop"),
    ],
)
def test_invalid_fields_are_refused(client, overrides, field):
    response = create(client, **overrides)

    assert response.status_code == 400
    assert field in response.json()["details"]


def test_an_inactive_category_is_refused(client):
    category = CategoryFactory(is_active=False)

    assert "category" in create(client, category=category.code).json()["details"]


def test_text_is_cleaned_and_phone_numbers_are_masked(client):
    body = create(
        client,
        title="  Robe\u200b  622 12 34 56 ",
        description="Taille 38.\r\n\r\n\r\n\r\nAppelez\tle +224 622 12 34 56\u202e.",
    ).json()

    assert body["title"] == "Robe [PHONE]"
    assert body["description"] == "Taille 38.\n\nAppelez le [PHONE]."


def test_markup_stays_plain_text(client):
    assert create(client, title="<b>Robe</b>").json()["title"] == "<b>Robe</b>"


def test_only_a_professional_creates(shop):
    response = create(client_for(UserFactory(verified=True)))

    assert (response.status_code, response.json()["code"]) == (403, "not_professional")


def test_anonymous_cannot_create():
    assert create(client_for(None)).status_code == 401


def test_a_shop_is_required():
    response = create(client_for(ProUserFactory(verified=True)))

    assert (response.status_code, response.json()["code"]) == (409, "shop_required")


def test_a_closed_shop_takes_no_new_listing():
    shop = ShopFactory()
    shop.transition_to(Shop.Status.CLOSED)

    response = create(client_for(shop.owner))

    assert (response.status_code, response.json()["code"]) == (409, "shop_closed")


def test_an_unpublished_shop_may_prepare_drafts():
    assert create(client_for(ShopFactory().owner)).status_code == 201


def test_an_anonymized_account_cannot_create(shop, client):
    account_services.anonymize_account(type(shop.owner).objects.get(pk=shop.owner.pk))

    response = create(client)

    assert (response.status_code, response.json()["code"]) == (401, "account_deleted")
    assert not Listing.objects.exists()


def test_the_owner_reads_a_draft(client):
    listing_id = create(client).json()["id"]

    response = client.get(listing_url(listing_id))

    assert response.status_code == 200
    assert response.json()["status"] == "draft"


def test_the_owner_changes_some_fields(client):
    listing_id = create(client).json()["id"]

    response = client.patch(
        listing_url(listing_id), {"price": 90_000, "stock": None}, format="json"
    )

    assert response.status_code == 200
    body = response.json()
    assert (body["price"], body["stock"], body["title"]) == (90_000, None, "Boubou brodé")


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"price": -5}, "price"),
        ({"price": None}, "price"),
        ({"title": " "}, "title"),
        ({"category": None}, "category"),
        ({"kind": "service"}, "kind"),
        ({"status": "published"}, "status"),
    ],
)
def test_an_invalid_change_is_refused_and_nothing_changes(client, changes, field):
    listing_id = create(client).json()["id"]

    response = client.patch(listing_url(listing_id), changes, format="json")

    assert response.status_code == 400
    assert field in response.json()["details"]
    assert Listing.objects.get(pk=listing_id).price == 150_000


def test_an_archived_listing_is_no_longer_modifiable(client):
    listing_id = create(client).json()["id"]
    Listing.objects.get(pk=listing_id).transition_to("archived", "owner")

    response = client.patch(listing_url(listing_id), {"price": 5}, format="json")

    assert (response.status_code, response.json()["code"]) == (409, "invalid_transition")


def test_a_third_party_learns_nothing_about_a_draft(client):
    listing_id = create(client).json()["id"]
    other = client_for(ActiveShopFactory().owner)

    for response in (
        other.get(listing_url(listing_id)),
        other.patch(listing_url(listing_id), {"price": -1}, format="json"),
        client_for(None).get(listing_url(listing_id)),
    ):
        assert response.status_code == 404
        assert response.json() == other.get(listing_url(987_654)).json()


def test_anonymous_cannot_modify(client):
    listing_id = create(client).json()["id"]

    response = client_for(None).patch(listing_url(listing_id), {"price": 5}, format="json")

    assert response.status_code == 401


def test_a_demoted_account_can_no_longer_modify(shop, client):
    listing_id = create(client).json()["id"]
    type(shop.owner).objects.filter(pk=shop.owner.pk).update(role="client")
    shop.owner.refresh_from_db()

    response = client_for(shop.owner).patch(listing_url(listing_id), {"price": 5}, format="json")

    assert (response.status_code, response.json()["code"]) == (403, "not_professional")


@pytest.mark.parametrize("title", ["\ufe0f", "\u0301\u0301", "\ue000", " \u200d\ufe0f\u0300 "])
def test_a_title_without_any_visible_character_is_refused(client, title):
    response = create(client, title=title)

    assert response.status_code == 400
    assert "title" in response.json()["details"]


@pytest.mark.parametrize("title", ["\U0001f389", "7", "?", "e\u0301"])
def test_a_title_with_one_visible_character_is_accepted(client, title):
    assert create(client, title=title).status_code == 201


def test_a_subcategory_of_an_inactive_root_is_refused(client):
    child = CategoryFactory(parent=CategoryFactory(is_active=False))
    listing_id = create(client).json()["id"]

    refused = create(client, category=child.code)
    changed = client.patch(listing_url(listing_id), {"category": child.code}, format="json")

    for response in (refused, changed):
        assert response.status_code == 400
        assert "category" in response.json()["details"]


def test_a_subcategory_of_an_active_root_is_accepted(client):
    child = CategoryFactory(parent=CategoryFactory())

    assert create(client, category=child.code).status_code == 201
