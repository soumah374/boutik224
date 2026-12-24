"""Aides des tests des annonces (BE-024)."""

from apps.accounts.models import User
from apps.referentials.tests.factories import CategoryFactory
from apps.shops.tests.factories import ActiveShopFactory

LISTINGS_URL = "/api/v1/listings/"


def listing_url(listing_id: int, suffix: str = "") -> str:
    return f"{LISTINGS_URL}{listing_id}/{suffix}"


def shop_listings_url(shop_id: int) -> str:
    return f"/api/v1/shops/{shop_id}/listings/"


def active_shop(**owner_fields):
    fields = {f"owner__{key}": value for key, value in owner_fields.items()}
    return ActiveShopFactory(**fields)


def owner_of(shop) -> User:
    return shop.owner


def payload(**overrides) -> dict:
    data = {
        "kind": "product",
        "title": "Boubou brodé",
        "description": "Bazin riche, fait à la main.",
        "price": 150_000,
        "category": CategoryFactory().code,
        "stock": 3,
    }
    data.update(overrides)
    return data
