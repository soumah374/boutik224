"""Aides des tests de la fidélité (BE-040)."""

from typing import Any

from rest_framework.test import APIClient

from apps.accounts.tests.factories import UserFactory
from apps.shops.tests.factories import ActiveShopFactory, ShopFactory

STAMPS = {"kind": "stamps", "goal": 10, "reward": "Une coupe offerte"}
POINTS = {"kind": "points", "goal": 500, "points_per_visit": 50, "reward": "Une retouche offerte"}


def url(shop_id: int) -> str:
    return f"/api/v1/shops/{shop_id}/loyalty-program/"


def models() -> Any:
    from apps.loyalty import models

    return models


def services() -> Any:
    from apps.loyalty import services

    return services


def client_for(user=None) -> APIClient:
    client = APIClient()
    if user is not None:
        client.force_authenticate(user)
    return client


def make_client():
    return UserFactory(verified=True)


def make_shop(**kwargs):
    return ActiveShopFactory(**kwargs)


def make_hidden_shop(**kwargs):
    return ShopFactory(**kwargs)


def create(shop, payload=STAMPS, user=None):
    return client_for(user or shop.owner).post(url(shop.pk), payload, format="json")


def make_program(shop, **terms):
    terms = {**STAMPS, **terms}
    return services().create_program(shop.owner, shop.pk, **terms)


def assert_error(response, status: int, code: str) -> None:
    assert response.status_code == status, response.content
    assert response.json()["code"] == code, response.content
