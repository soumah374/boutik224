"""Curseur forgé sur chaque liste paginée de l'API : format d'erreur commun, jamais de 500."""

import pytest

from apps.core.tests.test_pagination import BROKEN_CURSORS
from apps.shops.tests.factories import ActiveShopFactory

from .helpers import client_for
from .listing_helpers import LISTINGS_URL, shop_listings_url

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("cursor", BROKEN_CURSORS.values(), ids=BROKEN_CURSORS.keys())
@pytest.mark.parametrize("listing", ["shop", "mine", "gallery"])
def test_every_list_answers_a_broken_cursor(listing, cursor):
    shop = ActiveShopFactory()
    url, client = {
        "shop": (shop_listings_url(shop.pk), client_for(None)),
        "mine": (f"{LISTINGS_URL}mine/", client_for(shop.owner)),
        "gallery": (f"/api/v1/shops/{shop.pk}/realizations/", client_for(None)),
    }[listing]

    response = client.get(f"{url}?cursor={cursor}")

    assert response.status_code in (200, 404)
    if response.status_code == 404:
        assert set(response.json()) == {"code", "message", "details"}
        assert response.json()["code"] == "not_found"
