"""Aides des tests des transactions (BE-032)."""

from typing import Any

from rest_framework.test import APIClient

from apps.accounts.tests.factories import UserFactory
from apps.shops import services as shop_services
from apps.shops.tests.factories import ActiveShopFactory

URL = "/api/v1/transactions/"


def shop_transactions_url(shop_id: int) -> str:
    return f"/api/v1/shops/{shop_id}/transactions/"


def model() -> Any:
    from apps.trust.models import Transaction

    return Transaction


def client_for(user=None) -> APIClient:
    client = APIClient()
    if user is not None:
        client.force_authenticate(user)
    return client


def make_client():
    return UserFactory(verified=True)


def make_shop(**kwargs):
    return ActiveShopFactory(**kwargs)


def qr_url_of(shop) -> str:
    return shop_services.get_qr_links(shop.owner, shop).qr_url


def token_of(shop) -> str:
    return qr_url_of(shop).rstrip("/").rsplit("/", 1)[1]


def scan(user, value: str):
    return client_for(user).post(URL, {"qr_token": value}, format="json")
