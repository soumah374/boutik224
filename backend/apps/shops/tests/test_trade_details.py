"""Libellé et état des métiers détenus dans la réponse de la vitrine (BE-062-a)."""

import pytest

from apps.backoffice.tests.referential_helpers import act, patch, staff
from apps.referentials.tests.factories import TradeFactory
from apps.shops.models import Shop

from .factories import ActiveShopFactory, ShopFactory
from .helpers import SHOPS_URL, client_for, make_pro, make_refs, shop_url, valid_payload

pytestmark = pytest.mark.django_db

MINE_URL = f"{SHOPS_URL}mine/"
# Vitrine (avec quartier, commune, propriétaire), métiers, photos, médias.
READ_QUERIES = 4


def detail(trade, *, is_active=True):
    return {"code": trade.code, "name": trade.name, "is_active": is_active}


def held(shop_factory=ActiveShopFactory):
    """Vitrine à trois métiers dont l'ordre (position, puis code) n'est pas celui de l'ajout."""
    last = TradeFactory(code="alpha", name="Alpha", position=9)
    second = TradeFactory(code="couture", name="Couture", position=1)
    first = TradeFactory(code="broderie", name="Broderie", position=1, is_active=False)
    shop = shop_factory()
    shop.trades.set([last, second, first])
    return shop, [detail(first, is_active=False), detail(second), detail(last)]


def assert_details(response, expected):
    assert response.status_code in (200, 201), response.content
    body = response.json()
    assert body["trade_details"] == expected
    assert body["trades"] == [item["code"] for item in expected]


# ------------------------------------------------------------------ lecture
def test_the_public_shop_names_every_trade_it_holds(api_client):
    shop, expected = held()

    assert_details(api_client.get(shop_url(shop.pk)), expected)


def test_the_owner_reads_the_same_details():
    shop, expected = held(ShopFactory)

    assert_details(client_for(shop.owner).get(MINE_URL), expected)
    assert_details(client_for(shop.owner).get(shop_url(shop.pk)), expected)


def test_a_shop_without_trade_gives_an_empty_list():
    shop = ShopFactory()

    assert_details(client_for(shop.owner).get(MINE_URL), [])


@pytest.mark.parametrize("count", [1, 5])
def test_reading_a_shop_takes_the_same_queries_whatever_its_trades(
    count, api_client, django_assert_num_queries
):
    shop = ActiveShopFactory()
    shop.trades.set(TradeFactory.create_batch(count, is_active=False))
    client = client_for(shop.owner)

    with django_assert_num_queries(READ_QUERIES):
        public = api_client.get(shop_url(shop.pk))
    with django_assert_num_queries(READ_QUERIES):
        mine = client.get(MINE_URL)

    assert len(public.json()["trade_details"]) == count
    assert len(mine.json()["trade_details"]) == count


# ------------------------------------------------------------------ réponses d'écriture
def test_creating_and_updating_answer_with_the_details():
    refs = make_refs()
    trade, other = refs["trade"], refs["other_trade"]
    client = client_for(make_pro())

    created = client.post(SHOPS_URL, valid_payload(refs), format="json")
    assert_details(created, [detail(trade)])
    updated = client.patch(shop_url(created.json()["id"]), {"trades": [other.code]}, format="json")
    assert_details(updated, [detail(other)])


def test_a_removed_deactivated_trade_leaves_the_details():
    shop, expected = held()

    response = client_for(shop.owner).patch(
        shop_url(shop.pk), {"trades": ["couture", "alpha"]}, format="json"
    )

    assert_details(response, expected[1:])


# ------------------------------------------------------------------ back-office
def test_a_back_office_change_shows_on_the_next_read(api_client):
    shop = ActiveShopFactory()
    trade, admin = shop.trades.get(), staff()
    url = shop_url(shop.pk)
    assert_details(api_client.get(url), [detail(trade)])

    assert patch(admin, "trade", trade.code, name="Libellé corrigé").status_code == 200
    trade.refresh_from_db()
    assert_details(api_client.get(url), [detail(trade)])
    assert act(admin, "trade", trade.code, "deactivate").status_code == 200
    assert_details(api_client.get(url), [detail(trade, is_active=False)])
    assert act(admin, "trade", trade.code, "reactivate").status_code == 200
    assert_details(api_client.get(url), [detail(trade)])


# ------------------------------------------------------------------ écriture : inchangée
@pytest.mark.parametrize("value", [[], [{"code": "alpha", "name": "Pirate", "is_active": True}]])
def test_the_details_cannot_be_written(value):
    shop, expected = held()
    client = client_for(shop.owner)
    name = shop.name

    response = client.patch(
        shop_url(shop.pk), {"name": "Renommé", "trade_details": value}, format="json"
    )

    assert response.status_code == 400
    assert response.json()["code"] == "validation_error"
    assert list(response.json()["details"]) == ["trade_details"]
    assert Shop.objects.get(pk=shop.pk).name == name
    assert_details(client.get(MINE_URL), expected)


def test_the_details_are_refused_at_creation():
    refs = make_refs()
    body = valid_payload(refs, trade_details=[])

    response = client_for(make_pro()).post(SHOPS_URL, body, format="json")

    assert response.status_code == 400
    assert "trade_details" in response.json()["details"]
    assert not Shop.objects.exists()


def test_sending_the_answer_back_as_is_changes_nothing():
    shop, expected = held()
    client = client_for(shop.owner)
    body = client.get(MINE_URL).json()

    response = client.patch(shop_url(shop.pk), body, format="json")

    assert response.status_code == 400
    assert {"trade_details", "id", "status"} <= set(response.json()["details"])
    assert_details(client.get(MINE_URL), expected)


# ------------------------------------------------------------------ quartier et commune
def test_a_deactivated_quartier_and_commune_keep_their_names(api_client):
    """Déjà le cas avant BE-062-a : le formulaire peut s'appuyer sur la réponse de la vitrine."""
    shop = ActiveShopFactory()
    quartier, admin = shop.quartier, staff()
    commune = quartier.commune
    assert act(admin, "quartier", quartier.code, "deactivate").status_code == 200
    assert act(admin, "commune", commune.code, "deactivate").status_code == 200

    body = api_client.get(shop_url(shop.pk)).json()

    assert body["quartier"] == {"code": quartier.code, "name": quartier.name}
    assert body["commune"] == {"code": commune.code, "name": commune.name}
