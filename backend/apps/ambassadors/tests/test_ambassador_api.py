"""API de l'ambassadeur : profil, inscriptions et commissions, jamais celles d'autrui."""

import pytest
from django.utils import timezone

from apps.accounts.tests.factories import UserFactory
from apps.ambassadors import services
from apps.ambassadors.models import CommissionRate

from .factories import SHOP_POSITION, activate, make_admin, make_ambassador, make_shop, refer

pytestmark = pytest.mark.django_db

BASE = "/api/v1/ambassadors/me/"
REGISTRATIONS = f"{BASE}registrations/"
COMMISSIONS = f"{BASE}commissions/"


def signup(ambassador, *, active: bool = False):
    shop = make_shop(name="Atelier Mariama")
    shop.phone = "+224622999999"
    shop.save(update_fields=["phone"])
    refer(ambassador, shop)
    if active:
        services.record_field_visit(ambassador.user, shop.pk, location=SHOP_POSITION)
        activate(shop)
        services.record_activation(shop.pk)
    return shop


@pytest.fixture
def ambassador():
    return make_ambassador()


@pytest.fixture
def client(api_client, ambassador):
    api_client.force_authenticate(ambassador.user)
    return api_client


def test_my_profile(client, ambassador):
    assert client.get(BASE).json() == {"code": ambassador.code, "is_active": True}


@pytest.mark.parametrize("path", [BASE, REGISTRATIONS, COMMISSIONS])
def test_reserved_to_ambassadors(api_client, path):
    assert api_client.get(path).status_code == 401
    api_client.force_authenticate(UserFactory())
    response = api_client.get(path)
    assert (response.status_code, response.json()["code"]) == (403, "not_ambassador")


def test_a_disabled_ambassador_keeps_reading(client, ambassador):
    signup(ambassador)
    services.set_ambassador_active(make_admin(), ambassador.pk, False)
    assert client.get(BASE).json()["is_active"] is False
    assert len(client.get(REGISTRATIONS).json()["results"]) == 1


def test_a_registration_shows_only_what_is_needed(client, ambassador):
    CommissionRate.objects.create(amount=1000, effective_from=timezone.now())
    shop = signup(ambassador, active=True)
    (item,) = client.get(REGISTRATIONS).json()["results"]
    assert set(item) == {"id", "attached_at", "shop", "field_verified", "commission"}
    assert set(item["shop"]) == {"id", "name", "status", "trades", "quartier", "commune"}
    assert (item["shop"]["id"], item["shop"]["status"]) == (shop.pk, "active")
    assert item["commission"]["status"] == "due"
    assert item["commission"]["amount"] == 1000
    assert item["field_verified"] is True
    assert "+224" not in str(item)


def test_before_activation_there_is_no_commission(client, ambassador):
    signup(ambassador)
    (item,) = client.get(REGISTRATIONS).json()["results"]
    assert item["commission"] is None
    assert client.get(COMMISSIONS).json()["results"] == []


def test_an_ambassador_sees_only_their_own(client, ambassador):
    mine = signup(ambassador, active=True)
    signup(make_ambassador(), active=True)
    registrations = client.get(REGISTRATIONS).json()["results"]
    commissions = client.get(COMMISSIONS).json()["results"]
    assert [item["shop"]["id"] for item in registrations] == [mine.pk]
    assert [item["registration_id"] for item in commissions] == [registrations[0]["id"]]
    assert set(commissions[0]) == {
        "id",
        "registration_id",
        "status",
        "amount",
        "earned_at",
        "paid_at",
    }


def test_lists_are_paginated(client, ambassador):
    for _ in range(3):
        signup(ambassador, active=True)
    for path in (REGISTRATIONS, COMMISSIONS):
        page = client.get(path, {"limit": 2}).json()
        assert len(page["results"]) == 2
        assert len(client.get(page["next"]).json()["results"]) == 1


@pytest.mark.parametrize("count", [1, 4])
def test_no_n_plus_one(client, ambassador, count, django_assert_num_queries):
    for _ in range(count):
        signup(ambassador, active=True)
    # profil, inscriptions (+ commission), vitrines, métiers
    with django_assert_num_queries(4):
        assert len(client.get(REGISTRATIONS).json()["results"]) == count
    with django_assert_num_queries(2):
        assert len(client.get(COMMISSIONS).json()["results"]) == count
