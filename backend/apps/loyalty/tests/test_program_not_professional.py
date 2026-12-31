"""BE-068 (M1) : un compte remis en client ne crée plus de programme ni de version ; les cartes,
passages et récompenses des clients continuent."""

from typing import cast

import pytest

from apps.accounts import team_services
from apps.accounts.models import User
from apps.accounts.tests.factories import UserFactory
from apps.loyalty.models import ProgramVersion, Reward

from .helpers import (
    STAMPS,
    assert_error,
    client_for,
    create,
    make_client,
    make_program,
    make_shop,
    url,
)
from .test_credit import balance, confirm, visit, visits
from .test_rewards import use

pytestmark = pytest.mark.django_db(transaction=True)


def demote(user) -> None:
    admin = cast(User, UserFactory(role=User.Role.ADMIN, is_staff=True, verified=True))
    team_services.set_public_role(admin, user.pk, User.Role.CLIENT, reason="x")


def test_creating_a_program_is_refused():
    shop = make_shop()
    demote(shop.owner)

    assert_error(create(shop, STAMPS), 403, "not_professional")

    assert not ProgramVersion.objects.exists()


@pytest.mark.parametrize("body", [{"goal": 8}, {}])
def test_a_new_version_is_refused(body):
    shop = make_shop()
    make_program(shop)
    demote(shop.owner)

    response = client_for(shop.owner).patch(url(shop.pk), body, format="json")

    assert_error(response, 403, "not_professional")
    assert ProgramVersion.objects.count() == 1


def test_a_third_party_learns_nothing_about_the_role():
    shop = make_shop()
    assert_error(create(shop, user=make_client()), 403, "not_owner")


def test_cards_visits_and_rewards_go_on():
    shop, client = make_shop(), make_client()
    make_program(shop, goal=3)
    visits(shop, client, count=1)
    demote(shop.owner)

    for ago in (1, 2, 3):
        confirm(visit(shop, client, ago=ago))

    assert Reward.objects.filter(status="unlocked").exists()
    assert use(shop).status_code == 200
    assert balance(shop, client=client) == 1
    assert client_for(None).get(url(shop.pk)).status_code == 200


def test_the_program_can_still_be_stopped():
    shop = make_shop()
    make_program(shop)
    demote(shop.owner)

    assert client_for(shop.owner).delete(url(shop.pk)).status_code == 204


def test_a_team_member_with_a_shop_creates_no_program_nor_version():
    admin = cast(User, UserFactory(role=User.Role.ADMIN, is_staff=True, verified=True))
    shop, other = make_shop(), make_shop()
    make_program(other)
    for owner in (shop.owner, other.owner):
        team_services.set_team_role(admin, owner.pk, User.Role.MODERATOR, reason="Arrivée")

    assert_error(create(shop, STAMPS), 403, "not_professional")
    response = client_for(other.owner).patch(url(other.pk), {"goal": 8}, format="json")

    assert_error(response, 403, "not_professional")
    assert ProgramVersion.objects.count() == 1
