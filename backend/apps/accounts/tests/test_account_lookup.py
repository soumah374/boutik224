"""Retrouver le compte à suspendre (BE-067)."""

import pytest

from apps.accounts.models import User
from apps.shops.tests.factories import ActiveShopFactory

from .factories import ProUserFactory, UserFactory

pytestmark = pytest.mark.django_db

URL = "/api/v1/backoffice/accounts/lookup/"


def as_role(client, role):
    client.force_authenticate(UserFactory(role=role, is_staff=role in User.STAFF_ROLES))
    return client


def find(client, **body):
    return client.post(URL, body, format="json")


def test_an_account_is_found_by_id_number_or_shop(api_client):
    owner = ProUserFactory(phone="+224622000042", full_name="Sékou", verified=True)
    shop = ActiveShopFactory(owner=owner)
    as_role(api_client, User.Role.MODERATOR)

    for body in ({"account_id": owner.pk}, {"phone": "622 00 00 42"}, {"shop_id": shop.pk}):
        response = find(api_client, **body)
        assert response.status_code == 200, body
        found = response.json()
        assert found == {
            "id": owner.pk,
            "role": "pro",
            "name": "Sékou",
            "phone_hint": "**42",
            "is_active": True,
            "is_anonymized": False,
            "date_joined": found["date_joined"],
            "shop_id": shop.pk,
        }
        assert "622000042" not in response.content.decode()


def test_the_team_is_hidden_from_moderators(api_client):
    boss = UserFactory(role=User.Role.ADMIN, is_staff=True, phone="+224622000043")
    as_role(api_client, User.Role.MODERATOR)

    hidden = find(api_client, phone="622000043")
    unknown = find(api_client, phone="622999999")

    assert hidden.status_code == unknown.status_code == 404
    assert hidden.json() == unknown.json()
    as_role(api_client, User.Role.ADMIN)
    assert find(api_client, account_id=boss.pk).status_code == 200


@pytest.mark.parametrize(
    "body", [{}, {"account_id": 1, "shop_id": 1}, {"phone": "12"}, {"account_id": "abc"}]
)
def test_exactly_one_valid_criterion_is_required(api_client, body):
    as_role(api_client, User.Role.ADMIN)
    assert find(api_client, **body).status_code == 400


def test_lookups_are_limited_per_member(api_client, settings):
    settings.ACCOUNT_LOOKUP_LIMIT = 2
    as_role(api_client, User.Role.MODERATOR)
    codes = [find(api_client, account_id=999999).status_code for _ in range(3)]
    assert codes == [404, 404, 429]


def test_the_public_cannot_look_up_accounts(api_client):
    assert find(api_client, account_id=1).status_code == 401
    as_role(api_client, User.Role.CLIENT)
    assert find(api_client, account_id=1).status_code == 403
