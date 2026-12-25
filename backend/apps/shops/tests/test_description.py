"""BE-020-b : description publique de la vitrine."""

import pytest
from django.db import connection

from apps.shops.models import Shop

from .factories import ActiveShopFactory, ShopFactory
from .helpers import SHOPS_URL, client_for, make_pro, make_refs, shop_url, valid_payload
from .test_realizations_contract import SCHEMA

pytestmark = pytest.mark.django_db

TEXT = "Couture sur mesure et retouches.\n\nUn essai avant chaque finition."


def patch(shop, description):
    return client_for(shop.owner).patch(
        shop_url(shop.pk), {"description": description}, format="json"
    )


def stored(description: str) -> str:
    response = patch(ShopFactory(), description)
    assert response.status_code == 200, response.content
    return response.json()["description"]


def test_it_is_saved_at_creation_and_read_by_everyone():
    owner = make_pro()
    response = client_for(owner).post(
        SHOPS_URL, valid_payload(make_refs(), description=TEXT), format="json"
    )
    assert response.status_code == 201, response.content
    assert response.json()["description"] == TEXT
    assert client_for(owner).get(f"{SHOPS_URL}mine/").json()["description"] == TEXT


def test_the_public_page_shows_it():
    shop = ActiveShopFactory(description=TEXT)
    assert client_for(None).get(shop_url(shop.pk)).json()["description"] == TEXT


def test_it_is_optional_and_empty_by_default():
    response = client_for(make_pro()).post(SHOPS_URL, {"name": "Atelier"}, format="json")
    assert response.status_code == 201
    assert response.json()["description"] == ""


def test_an_active_shop_may_change_or_clear_it_and_nothing_else_moves():
    shop = ActiveShopFactory(description=TEXT)
    assert patch(shop, "Retouches").json()["description"] == "Retouches"
    response = patch(shop, "")
    assert (response.json()["description"], response.json()["name"]) == ("", shop.name)


def test_a_patch_without_it_leaves_it_unchanged():
    shop = ShopFactory(description=TEXT)
    response = client_for(shop.owner).patch(shop_url(shop.pk), {"name": "Neuf"}, format="json")
    assert response.json()["description"] == TEXT


def test_another_professional_cannot_change_it():
    shop = ActiveShopFactory(description=TEXT)
    other = client_for(make_pro("+224622654321"))
    response = other.patch(shop_url(shop.pk), {"description": "x"}, format="json")
    assert response.status_code == 403
    assert Shop.objects.get(pk=shop.pk).description == TEXT


def test_five_hundred_characters_at_most():
    assert stored("é" * 500) == "é" * 500
    response = patch(ShopFactory(), "é" * 501)
    assert response.status_code == 400
    assert "description" in response.json()["details"]


@pytest.mark.parametrize("value", [None, 12, ["a"], {"a": 1}, "a\x00b", "a\x1bb"])
def test_anything_but_plain_text_is_refused(value):
    response = patch(ShopFactory(), value)
    assert response.status_code == 400
    assert response.json()["code"] == "validation_error"


@pytest.mark.parametrize(
    ("written", "kept"),
    [
        ("  Couture  \r\n  et  retouches ", "Couture\net retouches"),
        ("Un\n\n\n\n\nDeux", "Un\n\nDeux"),
        ("Por\u200bte \u202een bois", "Porte en bois"),
        (" \n\u200b\n ", ""),
        ("<b>Couture</b>", "<b>Couture</b>"),
    ],
)
def test_it_is_cleaned_line_by_line(written, kept):
    assert stored(written) == kept


@pytest.mark.parametrize("number", ["622123456", "+224 622 12 34 56", "６２２１２３４５６"])
def test_phone_numbers_are_masked(number):
    assert stored(f"Appelez\n{number}") == "Appelez\n[PHONE]"


def test_it_is_cleaned_from_the_creation():
    body = {"name": "Atelier", "description": " Por\u200bte \nAppelez\n622123456 "}
    response = client_for(make_pro()).post(SHOPS_URL, body, format="json")
    assert response.status_code == 201, response.content
    assert response.json()["description"] == "Porte\nAppelez\n[PHONE]"
    assert Shop.objects.get(pk=response.json()["id"]).description == "Porte\nAppelez\n[PHONE]"


def test_the_previous_version_of_the_api_can_still_create_a_shop():
    """Déploiement à deux versions : l'ancienne n'envoie pas la colonne."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT column_default FROM information_schema.columns"
            " WHERE table_name = 'shops_shop' AND column_name = 'description'"
        )
        row = cursor.fetchone()
    assert row is not None and row[0].startswith("''")


def test_the_contract_documents_it():
    schemas = SCHEMA["components"]["schemas"]
    assert "description" in schemas["Shop"]["required"]
    for name in ("ShopWriteRequest", "PatchedShopWriteRequest"):
        assert schemas[name]["properties"]["description"]["maxLength"] == 500
    assert "description" not in schemas["ShopWriteRequest"]["required"]
