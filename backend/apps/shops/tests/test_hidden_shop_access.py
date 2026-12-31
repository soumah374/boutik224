"""BE-015-a (m4) : un tiers reçoit la même 404 sur toute route d'une vitrine non publiée."""

import pytest

from .factories import ActiveShopFactory, ShopFactory
from .helpers import OTHER_PHONE, client_for, make_pro, shop_url

pytestmark = pytest.mark.django_db

UNKNOWN_ID = 999_999

ROUTES = [
    ("patch", "", {"name": "Pirate"}),
    ("patch", "", {"status": "active"}),  # corps invalide : rien ne doit filtrer
    ("post", "activate/", None),
    ("post", "photos/", {"media_id": "5b0c1f5e-8f3b-4c1e-9d6a-2f4f7e0a1b11"}),
    ("post", "photos/", {}),
    ("put", "photos/order/", {"ids": [1]}),
    ("delete", "photos/1/", None),
    ("get", "qr/", None),
    ("post", "qr/rotate/", None),
    ("get", "qr/image.png", None),
    ("get", "qr/image.svg", None),
]


def call(client, method, shop_id, suffix, body):
    return getattr(client, method)(shop_url(shop_id, suffix), body, format="json")


@pytest.mark.parametrize("method,suffix,body", ROUTES)
def test_an_unpublished_shop_answers_exactly_like_an_unknown_one(method, suffix, body):
    shop = ShopFactory()
    client = client_for(make_pro(OTHER_PHONE))
    hidden = call(client, method, shop.pk, suffix, body)
    unknown = call(client, method, UNKNOWN_ID, suffix, body)
    assert (hidden.status_code, unknown.status_code) == (404, 404)
    assert hidden.content == unknown.content


@pytest.mark.parametrize("method,suffix,body", ROUTES)
def test_a_public_shop_still_answers_not_owner(method, suffix, body):
    shop = ActiveShopFactory()
    response = call(client_for(make_pro(OTHER_PHONE)), method, shop.pk, suffix, body)
    assert response.status_code == 403, response.content
    assert response.json()["code"] == "not_owner"


@pytest.mark.parametrize("method,suffix,body", ROUTES)
def test_an_anonymous_visitor_gets_401_whether_the_shop_exists_or_not(method, suffix, body):
    shop = ShopFactory()
    client = client_for(None)
    assert call(client, method, shop.pk, suffix, body).status_code == 401
    assert call(client, method, UNKNOWN_ID, suffix, body).status_code == 401
