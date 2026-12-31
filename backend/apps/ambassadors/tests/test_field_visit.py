"""Vérification terrain : visite enregistrée et badge public « vérifié terrain »."""

import pytest

from apps.accounts.models import User
from apps.accounts.tests.factories import UserFactory
from apps.ambassadors import services
from apps.ambassadors.models import FieldVisit
from apps.core.exceptions import DomainError
from apps.shops import services as shop_services

from .factories import (
    SHOP_POSITION,
    activate,
    make_admin,
    make_ambassador,
    make_shop,
    refer,
)

pytestmark = pytest.mark.django_db

POSITION = SHOP_POSITION
NEARBY = (9.5111, -13.7122)  # environ 210 m


def referred():
    ambassador, shop = make_ambassador(), make_shop()
    registration, _ = refer(ambassador, shop)
    return ambassador, shop, registration


def url(registration) -> str:
    return f"/api/v1/ambassadors/me/registrations/{registration.pk}/visits/"


def is_verified(shop) -> bool:
    shop.refresh_from_db()
    return shop.field_verified_at is not None


def refused(actor, shop) -> str:
    with pytest.raises(DomainError) as error:
        services.record_field_visit(actor, shop.pk)
    assert not is_verified(shop)
    return error.value.code


def test_the_ambassador_of_the_shop_verifies_it():
    ambassador, shop, _ = referred()
    visit, created = services.record_field_visit(ambassador.user, shop.pk, location=POSITION)
    assert created
    assert (visit.visitor_id, visit.shop_id) == (ambassador.user_id, shop.pk)
    assert (visit.location.y, visit.location.x) == POSITION
    assert is_verified(shop)
    assert shop.field_verified_at == visit.visited_at


def test_a_second_visit_the_same_day_is_not_duplicated():
    ambassador, shop, _ = referred()
    first, _ = services.record_field_visit(ambassador.user, shop.pk, location=POSITION)
    again, created = services.record_field_visit(ambassador.user, shop.pk, location=POSITION)
    assert (created, again.pk) == (False, first.pk)


@pytest.mark.parametrize("role", [User.Role.ADMIN, User.Role.MODERATOR])
def test_staff_verify_any_shop(role):
    shop = make_shop()
    services.record_field_visit(UserFactory(role=role), shop.pk)
    assert is_verified(shop)


def test_others_cannot_verify():
    ambassador, shop, _ = referred()
    assert refused(make_ambassador().user, shop) == "not_found"
    assert refused(shop.owner, shop) == "not_ambassador"
    services.set_ambassador_active(make_admin(), ambassador.pk, False)
    assert refused(ambassador.user, shop) == "ambassador_inactive"


def test_a_closed_shop_is_not_verified():
    ambassador, shop, _ = referred()
    shop.transition_to("closed")
    assert refused(ambassador.user, shop) == "shop_closed"


def test_staff_revoke_the_badge():
    ambassador, shop, _ = referred()
    services.record_field_visit(ambassador.user, shop.pk, location=POSITION)
    with pytest.raises(DomainError):
        services.revoke_field_verification(ambassador.user, shop.pk)
    services.revoke_field_verification(make_admin(), shop.pk)
    assert not is_verified(shop)
    assert FieldVisit.objects.count() == 1  # la trace reste


@pytest.mark.parametrize(
    ("change", "kept"), [({"name": "Autre"}, True), ({"quartier": None}, False)]
)
def test_a_moved_shop_loses_its_badge(change, kept):
    ambassador, shop, _ = referred()
    services.record_field_visit(ambassador.user, shop.pk, location=POSITION)
    shop_services.update_shop(shop.owner, shop, **change)
    assert is_verified(shop) is kept


def test_the_badge_is_public_but_not_the_visit_position(api_client):
    ambassador, shop, _ = referred()
    activate(shop)
    path = f"/api/v1/shops/{shop.pk}/"
    assert api_client.get(path).json()["field_verified"] is False
    services.record_field_visit(ambassador.user, shop.pk, location=NEARBY)
    response = api_client.get(path)
    assert response.json()["field_verified"] is True
    assert response.json()["location"] == {"lat": POSITION[0], "lng": POSITION[1]}
    assert str(NEARBY[0]) not in response.content.decode()


def test_api_records_a_visit(api_client):
    ambassador, shop, registration = referred()
    api_client.force_authenticate(ambassador.user)
    payload = {"location": {"lat": POSITION[0], "lng": POSITION[1]}}
    response = api_client.post(url(registration), payload, format="json")
    assert response.status_code == 201
    assert set(response.json()) == {"visited_at"}
    assert api_client.post(url(registration), payload, format="json").status_code == 200
    assert is_verified(shop)


def test_api_hides_the_registrations_of_others(api_client):
    _, shop, registration = referred()
    assert api_client.post(url(registration), {}, format="json").status_code == 401
    api_client.force_authenticate(make_ambassador().user)
    assert api_client.post(url(registration), {}, format="json").status_code == 404
    api_client.force_authenticate(shop.owner)
    response = api_client.post(url(registration), {}, format="json")
    assert (response.status_code, response.json()["code"]) == (403, "not_ambassador")
    assert not is_verified(shop)


@pytest.mark.parametrize(
    ("new_position", "kept"),
    [((9.50920, -13.71220), True), ((9.6, -13.7), False)],
)
def test_resending_the_same_position_keeps_the_badge(new_position, kept):
    ambassador, shop, _ = referred()
    shop_services.update_shop(shop.owner, shop, location=(9.5092000004, -13.7122000004))
    services.record_field_visit(ambassador.user, shop.pk, location=POSITION)
    shop_services.update_shop(shop.owner, shop, location=new_position)
    assert is_verified(shop) is kept
