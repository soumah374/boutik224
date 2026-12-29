"""Lectures des transactions : le client les siennes, le propriétaire celles de sa vitrine."""

import json

import pytest

from apps.accounts import services as account_services
from apps.accounts.tests.factories import ProUserFactory
from apps.shops.models import Shop

from .factories import ConfirmedTransactionFactory
from .helpers import URL, client_for, make_client, make_shop, model, shop_transactions_url

pytestmark = pytest.mark.django_db


def make_transaction(shop, client):
    return ConfirmedTransactionFactory(shop=shop, client=client)


def ids(response) -> list[int]:
    assert response.status_code == 200, response.content
    return [item["id"] for item in response.json()["results"]]


def test_client_sees_only_their_transactions_newest_first():
    client, shop = make_client(), make_shop()
    first = make_transaction(shop, client)
    second = make_transaction(make_shop(), client)
    make_transaction(shop, make_client())
    response = client_for(client).get(URL)
    assert ids(response) == [second.pk, first.pk]
    assert response.json()["results"][1]["shop"] == {"id": shop.pk, "name": shop.name}


def test_client_list_is_paginated_by_cursor():
    client = make_client()
    created = [make_transaction(make_shop(), client).pk for _ in range(3)]
    page = client_for(client).get(URL, {"limit": 2})
    assert ids(page) == created[:0:-1]
    assert "cursor=" in page.json()["next"]
    assert ids(client_for(client).get(page.json()["next"])) == created[:1]


def test_client_list_has_no_n_plus_one(django_assert_num_queries):
    client = make_client()
    make_transaction(make_shop(), client)
    api = client_for(client)
    with django_assert_num_queries(3) as captured:
        api.get(URL)
    for _ in range(4):
        make_transaction(make_shop(), client)
    with django_assert_num_queries(len(captured.captured_queries)):
        assert len(ids(api.get(URL))) == 5


def test_owner_sees_transactions_without_any_client_data():
    shop, client = make_shop(), make_client()
    client.full_name = "Aissatou Diallo"
    client.save(update_fields=["full_name"])
    created = make_transaction(shop, client)
    make_transaction(make_shop(), client)
    response = client_for(shop.owner).get(shop_transactions_url(shop.pk))
    assert ids(response) == [created.pk]
    (item,) = response.json()["results"]
    assert set(item) == {"id", "method", "status", "day", "created_at", "confirmed_at"}
    body = json.dumps(response.json(), ensure_ascii=False)
    assert "Aissatou" not in body
    assert client.phone[-9:] not in body


def test_owner_list_has_no_n_plus_one(django_assert_num_queries):
    shop = make_shop()
    make_transaction(shop, make_client())
    api = client_for(shop.owner)
    with django_assert_num_queries(2) as captured:
        api.get(shop_transactions_url(shop.pk))
    for _ in range(4):
        make_transaction(shop, make_client())
    with django_assert_num_queries(len(captured.captured_queries)):
        assert len(ids(api.get(shop_transactions_url(shop.pk)))) == 5


def test_shop_list_is_for_the_owner_only():
    shop = make_shop()
    url = shop_transactions_url(shop.pk)
    assert client_for(None).get(url).status_code == 401
    for stranger in (make_client(), ProUserFactory(verified=True)):
        response = client_for(stranger).get(url)
        assert response.status_code == 403
        assert response.json()["code"] == "not_owner"


def test_hidden_or_unknown_shop_is_not_revealed():
    shop = make_shop()
    stranger = client_for(make_client())
    shop.transition_to(Shop.Status.SUSPENDED)
    hidden = stranger.get(shop_transactions_url(shop.pk))
    unknown = stranger.get(shop_transactions_url(999_999))
    assert hidden.status_code == unknown.status_code == 404
    assert hidden.json() == unknown.json()
    assert client_for(shop.owner).get(shop_transactions_url(shop.pk)).status_code == 200


def test_deleted_account_keeps_the_history_without_personal_data():
    shop, client = make_shop(), make_client()
    created = make_transaction(shop, client)
    account_services.anonymize_account(client)
    assert model().objects.get().pk == created.pk
    columns = {field.attname for field in model()._meta.concrete_fields}
    assert columns == {
        "id",
        "shop_id",
        "client_id",
        "method",
        "status",
        "day",
        "created_at",
        "confirmed_at",
        "expired_at",
        "cancelled_at",
        # BE-033 : code en attente et empreinte temporaire, effacés (jamais le numéro).
        "client_phone_hash",
        "code_hash",
        "code_attempts",
        "expires_at",
    }
    row = model().objects.get()
    assert (row.client_phone_hash, row.code_hash, row.expires_at) == ("", "", None)
