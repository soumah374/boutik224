"""BE-076 : seules les vitrines en ligne, sans contact ni position, et leurs filtres."""

import logging
from typing import Any

import pytest

from apps.accounts.models import User
from apps.core.log_filters import RedactionFilter
from apps.listings.tests.factories import ReadyMediaFactory
from apps.referentials.tests.factories import TradeFactory
from apps.shops.models import Shop, ShopPhoto
from apps.shops.tests.factories import ShopFactory

from .helpers import commune, publish, quartier
from .shop_helpers import URL, named, names, search

pytestmark = pytest.mark.django_db


def _hidden(state: str) -> Any:
    if state == "registered":
        return ShopFactory(name="Wontanara")
    if state == "phone_verified":
        shop: Any = ShopFactory(name="Wontanara")
        shop.transition_to(Shop.Status.PHONE_VERIFIED)
        return shop
    shop = named("Wontanara")
    if state == "suspended":
        shop.transition_to(Shop.Status.SUSPENDED)
    elif state == "closed":
        shop.transition_to(Shop.Status.CLOSED)
    else:
        User.objects.filter(pk=shop.owner_id).update(is_active=False)
    return shop


STATES = ["registered", "phone_verified", "suspended", "closed", "owner_disabled"]


@pytest.mark.parametrize("state", STATES)
@pytest.mark.parametrize("params", [{"q": "wontanara"}, {"q": "wontanra"}, {}])
def test_a_hidden_shop_leaves_no_trace(api_client, state, params):
    _hidden(state)

    response = search(api_client, **params)

    assert response.json() == {"next": None, "results": []}


def test_hidden_shops_change_neither_pages_nor_order(api_client):
    for n in range(3):
        named(f"Wontanara {n}")
    before = search(api_client, q="wontanara", limit=3).json()
    for state in STATES:
        _hidden(state)

    assert search(api_client, q="wontanara", limit=3).json() == before
    assert before["next"] is None


def test_a_card_has_what_the_screen_shows_and_nothing_more(api_client):
    place = quartier(commune("kaloum"))
    current = named("Chez Fatou", quartier=place, north=0.001, rating=(4.5, 12))
    Shop.objects.filter(pk=current.pk).update(
        phone="+224622000111", whatsapp_phone="+224622000222", description="Bienvenue"
    )

    (item,) = search(api_client, q="fatou").json()["results"]

    assert set(item) == {
        "id",
        "name",
        "trades",
        "quartier",
        "commune",
        "images",
        "rating_average",
        "rating_count",
    }
    assert item["id"] == current.pk
    assert item["commune"] == {"code": "kaloum", "name": "Kaloum"}
    assert item["quartier"] == {"code": place.code, "name": place.name}
    assert item["trades"] == [current.trades.get().code]
    assert (item["rating_average"], item["rating_count"]) == (4.5, 12)


def test_the_cover_is_the_first_ready_photo_as_on_the_shop_page(api_client):
    current = named("Chez Fatou")
    second = ReadyMediaFactory(owner=current.owner)
    current.photos.create(media_id=second.pk, storage_key=str(second.pk), position=99)
    page = api_client.get(f"/api/v1/shops/{current.pk}/").json()

    (item,) = search(api_client).json()["results"]

    assert set(item["images"]) == {"200", "600", "1200"}
    assert item["images"] == page["photos"][0]["images"]


def test_a_shop_whose_photos_are_gone_has_an_empty_cover(api_client):
    current = named("Chez Fatou")
    ShopPhoto.objects.filter(shop=current).delete()

    (item,) = search(api_client).json()["results"]

    assert item["images"] == {}


def test_a_phone_number_written_in_a_name_is_masked(api_client):
    named("Fatou Couture 622 00 01 11")

    (item,) = search(api_client, q="fatou").json()["results"]

    assert "622" not in item["name"]
    assert item["name"].startswith("Fatou Couture")


def test_filters_alone_or_with_the_name(api_client):
    kaloum, ratoma = commune("kaloum"), commune("ratoma")
    almamya, kipe = quartier(kaloum), quartier(ratoma)
    sewing = TradeFactory(code="couture")
    first = named("Chez Fatou", quartier=almamya)
    first.trades.add(sewing)
    named("Fatou Alimentation", quartier=kipe)
    named("Chez Binta", quartier=kipe).trades.add(sewing)

    assert names(api_client, q="fatou", commune="kaloum") == ["Chez Fatou"]
    assert names(api_client, quartier=almamya.code) == ["Chez Fatou"]
    assert set(names(api_client, trade="couture")) == {"Chez Fatou", "Chez Binta"}
    assert names(api_client, trade="couture", commune="ratoma") == ["Chez Binta"]
    assert names(api_client, q="fatou", trade="couture", commune="ratoma") == []


@pytest.mark.parametrize("field", ["trade", "commune", "quartier"])
def test_an_unknown_code_is_refused(api_client, field):
    response = search(api_client, **{field: "inconnu"})

    assert response.status_code == 400
    assert field in response.json()["details"]


def test_without_name_nor_filter_the_latest_shops_come_first(api_client):
    """Comme `/search/`, qui liste les annonces les plus récentes."""
    for name in ("Première", "Deuxième", "Troisième"):
        named(name)

    assert names(api_client) == ["Troisième", "Deuxième", "Première"]
    assert names(api_client, q="") == ["Troisième", "Deuxième", "Première"]


def test_a_boosted_listing_gives_its_shop_no_advantage(api_client):
    zone = commune("kaloum")
    plain = named("Fatou Couture")
    paying = named("Fatou Couture Plus")
    publish(shop=paying, boosted_in=zone)

    assert names(api_client, q="fatou couture") == [plain.name, paying.name]


def test_anonymous_requests_are_limited_like_the_listing_search(api_client, settings):
    settings.API_THROTTLE_ANON_PER_MINUTE = 2

    codes = [search(api_client).status_code for _ in range(3)]

    assert codes == [200, 200, 429]


def test_a_number_typed_in_the_search_never_reaches_the_logs(api_client, caplog):
    caplog.handler.addFilter(RedactionFilter())
    with caplog.at_level(logging.DEBUG):
        api_client.get(URL, {"q": "622000111", "commune": "inconnue"})

    assert "622000111" not in caplog.text
