"""Désactivation d'un référentiel (BE-062) : il sort des nouveaux choix sans casser l'existant."""

from datetime import timedelta

import pytest
from django.core.cache import cache
from django.utils import timezone
from freezegun import freeze_time

from apps.payments.tests.boost_helpers import confirm, deliver_paid, order_for
from apps.payments.tests.factories import TariffFactory
from apps.payments.tests.helpers import boost_request, post_order, published_listing
from apps.referentials.tests.factories import (
    CategoryFactory,
    CommuneFactory,
    QuartierFactory,
    TradeFactory,
)
from apps.search.tests import helpers as search_helpers
from apps.shops.tests.factories import ActiveShopFactory
from apps.trust.tests.helpers import client_for

from .referential_helpers import act, patch, staff

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _clean_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def admin():
    return staff()


def deactivate(admin, kind, item):
    assert act(admin, kind, item.code, "deactivate").status_code == 200


def patch_shop(shop, **body):
    return client_for(shop.owner).patch(f"/api/v1/shops/{shop.pk}/", body, format="json")


def patch_listing(listing, **body):
    url = f"/api/v1/listings/{listing.pk}/"
    return client_for(listing.shop.owner).patch(url, body, format="json")


def public_codes(api_client, name: str) -> set[str]:
    rows = api_client.get(f"/api/v1/ref/{name}/").json()
    nested = [sub for row in rows for sub in row.get("quartiers", row.get("children", []))]
    return {row["code"] for row in rows + nested}


# ------------------------------------------------------------------ métiers et quartiers
def test_a_shop_keeps_a_deactivated_trade_but_cannot_take_it_again(admin, api_client):
    shop = ActiveShopFactory()
    old, new = shop.trades.get(), TradeFactory()
    deactivate(admin, "trade", old)

    assert old.code not in public_codes(api_client, "trades")
    assert client_for(shop.owner).get(f"/api/v1/shops/{shop.pk}/").json()["trades"] == [old.code]
    kept = patch_shop(shop, trades=[old.code, new.code], name="Renommé")
    assert kept.status_code == 200, kept.json()
    assert set(kept.json()["trades"]) == {old.code, new.code}

    assert patch_shop(shop, trades=[new.code]).status_code == 200
    again = patch_shop(shop, trades=[old.code])

    assert again.status_code == 400
    assert "trades" in again.json()["details"]


def test_another_shop_cannot_take_a_deactivated_trade(admin):
    trade = TradeFactory()
    deactivate(admin, "trade", trade)

    response = patch_shop(ActiveShopFactory(), trades=[trade.code])

    assert response.status_code == 400


@pytest.mark.parametrize("deactivated", ["quartier", "commune"])
def test_a_shop_stays_readable_and_editable_in_a_deactivated_place(admin, api_client, deactivated):
    shop = ActiveShopFactory()
    quartier = shop.quartier
    deactivate(admin, deactivated, quartier if deactivated == "quartier" else quartier.commune)

    assert quartier.code not in public_codes(api_client, "communes")
    seen = client_for(shop.owner).get(f"/api/v1/shops/{shop.pk}/").json()
    assert seen["quartier"]["code"] == quartier.code
    assert seen["commune"]["code"] == quartier.commune.code
    response = patch_shop(shop, quartier=quartier.code, name="Renommé")

    assert response.status_code == 200, response.json()
    other = patch_shop(ActiveShopFactory(), quartier=quartier.code)
    assert other.status_code == 400


def test_a_shop_cannot_return_to_a_deactivated_quartier(admin):
    shop = ActiveShopFactory()
    old, new = shop.quartier, QuartierFactory()
    deactivate(admin, "quartier", old)
    assert patch_shop(shop, quartier=new.code).status_code == 200

    assert patch_shop(shop, quartier=old.code).status_code == 400


# ------------------------------------------------------------------------- catégories
@pytest.mark.parametrize("deactivated", ["itself", "root"])
def test_a_listing_keeps_a_deactivated_category(admin, api_client, deactivated):
    root = CategoryFactory()
    category = CategoryFactory(parent=root)
    listing = published_listing()
    type(listing).objects.filter(pk=listing.pk).update(category=category)
    deactivate(admin, "category", category if deactivated == "itself" else root)

    assert category.code not in public_codes(api_client, "categories")
    seen = client_for(listing.shop.owner).get(f"/api/v1/listings/{listing.pk}/").json()
    assert seen["category"]["code"] == category.code
    response = patch_listing(listing, category=category.code, price=1_000)

    assert response.status_code == 200, response.json()
    other = patch_listing(published_listing(), category=category.code)
    assert other.status_code == 400


def test_reactivation_brings_the_children_back(admin, api_client):
    root = CategoryFactory()
    child = CategoryFactory(parent=root)
    deactivate(admin, "category", root)
    child.refresh_from_db()
    assert child.is_active  # pas de cascade : la sous-catégorie est seulement cachée

    act(admin, "category", root.code, "reactivate")

    assert {root.code, child.code} <= public_codes(api_client, "categories")


# ------------------------------------------------- communes : tarifs, commandes, boosts
def test_orders_and_tariffs_of_a_deactivated_commune_stay(admin, api_client):
    """Boost terminé : la commune se désactive (voir `test_commune_boost_guard.py`)."""
    commune = CommuneFactory()
    tariff = TariffFactory(commune=commune)
    listing = published_listing()
    order = order_for(listing, commune)
    confirm(order)
    deliver_paid(order)
    with freeze_time(timezone.now() + timedelta(days=8)):
        deactivate(admin, "commune", commune)

    buyer = client_for(listing.shop.owner)
    assert buyer.get(f"/api/v1/payments/orders/{order.pk}/").json()["commune"] == {
        "code": commune.code,
        "name": commune.name,
    }
    tariffs = client_for(admin).get("/api/v1/backoffice/settings/tariffs/").json()["results"]
    assert commune.code in {(row["commune"] or {}).get("code") for row in tariffs}
    withdrawn = client_for(admin).post(
        f"/api/v1/backoffice/settings/tariffs/{tariff.pk}/withdraw/",
        {"reason": "Commune fermée."},
        format="json",
    )
    assert withdrawn.status_code == 200, withdrawn.json()
    renewal = post_order(buyer, boost_request(listing, commune))
    assert renewal.status_code == 400
    assert "commune" in renewal.json()["details"]


# ------------------------------------------------------------------------- recherche
def test_listings_stay_searchable_but_the_deactivated_filter_is_refused(admin, api_client):
    zone = search_helpers.commune("fermee")
    category = CategoryFactory(name="Poterie")
    shop = search_helpers.shop(quartier=search_helpers.quartier(zone))
    trade = shop.trades.get()
    listing = search_helpers.publish(shop=shop, category=category)
    for kind, item in [("commune", zone), ("category", category), ("trade", trade)]:
        deactivate(admin, kind, item)

    assert search_helpers.ids(api_client) == [listing.pk]
    assert search_helpers.ids(api_client, q="poterie") == [listing.pk]
    for name, item in [("commune", zone), ("category", category), ("trade", trade)]:
        response = search_helpers.search(api_client, **{name: item.code})
        assert response.status_code == 400, name


def test_moving_the_quartier_removes_the_boost_from_the_commune_search(admin, api_client):
    """Comportement existant, décrit et à trancher : la zone du boost est la commune payée, le
    filtre par commune suit le quartier de la vitrine."""
    paid = search_helpers.commune("payee")
    other = search_helpers.commune("autre", north=0.05)
    quartier = search_helpers.quartier(paid)
    place = search_helpers.shop(quartier=quartier)
    listing = search_helpers.publish(shop=place, boosted_in=paid)
    assert search_helpers.ids(api_client, commune=paid.code) == [listing.pk]

    moved = patch(admin, "quartier", quartier.code, commune=other.code)

    assert moved.status_code == 200, moved.json()
    assert search_helpers.ids(api_client, commune=paid.code) == []
    hit = search_helpers.search(api_client, commune=other.code).json()["results"][0]
    assert (hit["id"], hit["is_boosted"]) == (listing.pk, False)
