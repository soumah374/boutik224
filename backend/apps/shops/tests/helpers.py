"""Aides des tests de la vitrine (BE-020)."""

from django.contrib.gis.geos import Point
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.referentials.models import Commune, Quartier, Trade

PHONE = "+224622123456"
OTHER_PHONE = "+224622654321"
THIRD_PHONE = "+224664112233"

SHOPS_URL = "/api/v1/shops/"


def shop_url(shop_id, suffix: str = "") -> str:
    return f"{SHOPS_URL}{shop_id}/{suffix}"


def make_pro(phone: str = PHONE, *, verified: bool = True, role: str = User.Role.PRO) -> User:
    user = User.objects.create_user(phone, role=role)
    if verified:
        user.mark_phone_verified()
    return user


def make_refs() -> dict:
    commune = Commune.objects.create(code="kaloum", name="Kaloum", centroid=Point(-13.71, 9.51))
    quartier = Quartier.objects.create(code="almamya", name="Almamya", commune=commune)
    other = Quartier.objects.create(code="boulbinet", name="Boulbinet", commune=commune)
    trade = Trade.objects.create(code="couture", name="Couture")
    other_trade = Trade.objects.create(code="menuiserie", name="Menuiserie")
    return {
        "commune": commune,
        "quartier": quartier,
        "other_quartier": other,
        "trade": trade,
        "other_trade": other_trade,
    }


def client_for(user: User | None) -> APIClient:
    client = APIClient()
    if user is not None:
        client.force_authenticate(user)
    return client


def valid_payload(refs: dict, **overrides) -> dict:
    body = {
        "name": "Atelier Mariama",
        "trades": [refs["trade"].code],
        "quartier": refs["quartier"].code,
        "location": {"lat": 9.5092, "lng": -13.7122},
        "opening_hours": {"mon": [["08:00", "18:00"]], "sat": [["09:00", "13:00"]]},
        "phone": "622 12 34 56",
        "whatsapp": "+224 622 12 34 56",
    }
    body.update(overrides)
    return body


def give_photo(shop, owner=None):
    """Rattache à la vitrine une photo réellement envoyée (média prêt du propriétaire)."""
    from apps.listings.tests.factories import ReadyMediaFactory
    from apps.shops import photo_services

    owner = owner or shop.owner
    return photo_services.add_photo(owner, shop, ReadyMediaFactory(owner=owner).pk)[0]
