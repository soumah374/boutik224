"""Une session de l'admin Django ouverte avant une suspension ou un changement de rôle meurt pour
de bon (BE-067, revue QA B1)."""

import pytest
from django.contrib.auth.base_user import AbstractBaseUser
from django.urls import reverse

from apps.accounts import team_services
from apps.accounts.models import User
from apps.ambassadors import services as ambassador_services

from .factories import UserFactory
from .test_admin_guards import change, fresh, logged, team_user

pytestmark = pytest.mark.django_db


def opens_admin(client) -> bool:
    return client.get(reverse("admin:index")).status_code == 200


def suspend_and_reactivate(actor, user):
    team_services.suspend_account(actor, user.pk, reason="x")
    team_services.reactivate_account(actor, user.pk, reason="y")


def remove_and_reappoint(actor, user):
    team_services.remove_from_team(actor, user.pk, reason="x")
    team_services.set_team_role(actor, user.pk, User.Role.ADMIN, reason="y")


def demote(actor, user):
    team_services.set_team_role(actor, user.pk, User.Role.MODERATOR, reason="x")


@pytest.mark.parametrize("change_of", [suspend_and_reactivate, remove_and_reappoint, demote])
def test_an_older_session_never_comes_back(change_of):
    victim, actor = team_user(), team_user()
    bystander = team_user()
    stolen, mine, theirs = logged(victim), logged(actor), logged(bystander)
    assert opens_admin(stolen)

    change_of(actor, victim)

    assert not opens_admin(stolen)
    assert opens_admin(mine) and opens_admin(theirs)
    assert opens_admin(logged(fresh(victim)))  # une nouvelle connexion, elle, marche


@pytest.mark.parametrize(
    "steps",
    [
        [{"is_active": None, "team_reason": "x"}, {"is_active": "on", "team_reason": "y"}],
        [{"role": "client", "team_reason": "x"}, {"role": "admin", "team_reason": "y"}],
    ],
)
def test_the_same_holds_through_the_django_admin(steps):
    victim, actor = team_user(), team_user()
    stolen, mine = logged(victim), logged(actor)

    for step in steps:
        assert change(mine, fresh(victim), **step).status_code == 302

    assert not opens_admin(stolen)
    assert opens_admin(mine)


def test_a_reactivation_closes_sessions_left_by_an_older_suspension():
    """Compte désactivé avant ce correctif : aucune suspension n'a rien fermé."""
    victim = team_user()
    stolen = logged(victim)
    User.objects.filter(pk=victim.pk).update(is_active=False)

    team_services.reactivate_account(team_user(), victim.pk, reason="y")

    assert not opens_admin(stolen)


def test_a_suspension_alone_already_voids_the_session_hash():
    victim = team_user()
    before = victim.get_session_auth_hash()

    team_services.suspend_account(team_user(), victim.pk, reason="x")

    assert fresh(victim).get_session_auth_hash() != before


def test_naming_an_ambassador_voids_the_session_hash():
    user = UserFactory(verified=True)
    before = user.get_session_auth_hash()

    ambassador_services.grant_ambassador(team_user(), user)

    assert fresh(user).get_session_auth_hash() != before


def test_accounts_never_touched_keep_their_session_at_deployment():
    member = team_user()
    assert member.get_session_auth_hash() == AbstractBaseUser.get_session_auth_hash(member)


def test_a_key_rotation_still_keeps_the_sessions(settings):
    victim, actor = team_user(), team_user()
    suspend_and_reactivate(actor, victim)
    client = logged(fresh(victim))

    settings.SECRET_KEY_FALLBACKS = [settings.SECRET_KEY]
    settings.SECRET_KEY = "nouvelle-cle-de-test-" * 3

    assert opens_admin(client)
