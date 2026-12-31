"""Rôles internes (BE-067) : nommer, changer, retirer."""

import pytest

from apps.accounts import team_services
from apps.accounts.errors import (
    AccountAnonymizedError,
    AccountNotEligibleError,
    AccountNotFoundError,
    OwnAccountError,
    TeamForbiddenError,
)
from apps.accounts.models import Device, User
from apps.accounts.services import anonymize_account
from apps.ambassadors import services as ambassador_services
from apps.ambassadors.tests.factories import make_ambassador
from apps.core.models import AuditEntry
from apps.payments.tests.threads import meeting, together
from apps.shops.tests.factories import ActiveShopFactory

from .factories import ProUserFactory, UserFactory
from .otp_helpers import PHONE
from .session_helpers import list_devices, login, refresh

pytestmark = pytest.mark.django_db

REASON = "Renfort de l'équipe."
TEAM = "/api/v1/backoffice/team/"


def admin(**extra):
    return UserFactory(role=User.Role.ADMIN, is_staff=True, verified=True, **extra)


def moderator(**extra):
    return UserFactory(role=User.Role.MODERATOR, is_staff=True, verified=True, **extra)


def fresh(user):
    return User.objects.get(pk=user.pk)


def appoint(actor, user, role=User.Role.MODERATOR, reason=REASON):
    return team_services.set_team_role(actor, user.pk, role, reason=reason)


def remove(actor, user, reason="Fin de mission."):
    return team_services.remove_from_team(actor, user.pk, reason=reason)


@pytest.mark.parametrize("role", [User.Role.MODERATOR, User.Role.ADMIN])
def test_appointing_sets_the_role_and_the_staff_flag(role):
    user, actor = UserFactory(verified=True), admin()

    appoint(actor, user, role)

    found = fresh(user)
    assert (found.role, found.is_staff, found.is_superuser) == (role, True, False)
    entry = AuditEntry.objects.get()
    assert (entry.action, entry.actor_id, entry.target_id) == ("team.appointed", actor.pk, user.pk)
    assert entry.details == {"from": "client", "to": role}


def test_every_role_change_revokes_the_devices(api_client, sms_outbox):
    user, actor = UserFactory(phone=PHONE, verified=True), admin()
    for change in (
        lambda: appoint(actor, user),
        lambda: appoint(actor, user, User.Role.ADMIN),
        lambda: appoint(actor, user),
        lambda: remove(actor, user),
    ):
        tokens = login(api_client, sms_outbox)
        change()
        assert list_devices(api_client, tokens["access"]).status_code == 401
        assert refresh(api_client, tokens["refresh"]).status_code == 401
        assert not Device.objects.filter(user=user, revoked_at__isnull=True).exists()
    assert [row.action for row in AuditEntry.objects.order_by("pk")] == [
        "team.appointed",
        "team.role_changed",
        "team.role_changed",
        "team.removed",
    ]


def test_the_same_role_twice_changes_nothing(api_client, sms_outbox):
    user, actor = UserFactory(phone=PHONE, verified=True), admin()
    appoint(actor, user)
    tokens = login(api_client, sms_outbox)

    appoint(actor, user)

    assert list_devices(api_client, tokens["access"]).status_code == 200
    assert AuditEntry.objects.count() == 1


def test_leaving_the_team_drops_every_django_right():
    from django.contrib.auth.models import Group, Permission

    user, actor = UserFactory(verified=True), admin(is_superuser=True)
    appoint(actor, user, User.Role.ADMIN)
    user.groups.add(Group.objects.create(name="support"))
    user.user_permissions.add(Permission.objects.first())
    User.objects.filter(pk=user.pk).update(is_superuser=True)

    remove(actor, user)

    found = fresh(user)
    assert (found.is_staff, found.is_superuser, found.role) == (False, False, "client")
    assert not found.groups.exists() and not found.user_permissions.exists()


def test_rights_planted_before_an_appointment_do_not_come_alive():
    from django.contrib.auth.models import Permission

    user = UserFactory(verified=True)
    user.user_permissions.add(Permission.objects.get(codename="generate_admin_otp"))

    appoint(admin(), user)

    assert not fresh(user).has_perm("accounts.generate_admin_otp")


def test_a_demoted_administrator_loses_the_superuser_flag_and_rights():
    target = admin(is_superuser=True)

    appoint(admin(is_superuser=True), target, User.Role.MODERATOR)

    found = fresh(target)
    assert (found.role, found.is_staff, found.is_superuser) == ("moderator", True, False)


# ------------------------------------------------------------------- retour au public
def test_a_professional_gets_his_role_and_shop_back():
    owner = ProUserFactory(verified=True)
    shop = ActiveShopFactory(owner=owner)
    actor = admin()
    appoint(actor, owner)

    remove(actor, owner)

    assert fresh(owner).role == "pro"
    assert fresh(owner).shop.pk == shop.pk


def test_a_professional_without_a_shop_stays_a_professional():
    user, actor = ProUserFactory(verified=True), admin()
    appoint(actor, user)
    appoint(actor, user, User.Role.ADMIN)

    remove(actor, user)

    assert fresh(user).role == "pro"


def test_an_ambassador_gets_his_role_and_profile_back():
    profile = make_ambassador()
    actor = admin()
    appoint(actor, profile.user)

    remove(actor, profile.user)

    found = fresh(profile.user)
    assert found.role == "ambassador"
    assert found.ambassador_profile.code == profile.code


def test_a_member_appointed_outside_the_journal_falls_back_on_his_data():
    owner = ProUserFactory(verified=True)
    ActiveShopFactory(owner=owner)
    profile = make_ambassador()
    plain = moderator()
    User.objects.filter(pk__in=[owner.pk, profile.user_id]).update(
        role=User.Role.MODERATOR, is_staff=True
    )
    actor = admin()

    for user in (owner, profile.user, plain):
        remove(actor, user)

    assert [fresh(u).role for u in (owner, profile.user, plain)] == ["pro", "ambassador", "client"]


# ------------------------------------------------------------------------------ refus
@pytest.mark.parametrize("role", [User.Role.CLIENT, User.Role.MODERATOR])
def test_only_an_administrator_manages_the_team(role):
    actor = UserFactory(role=role, is_staff=role in User.STAFF_ROLES, verified=True)
    target = UserFactory(verified=True)
    with pytest.raises(TeamForbiddenError):
        appoint(actor, target)
    with pytest.raises(TeamForbiddenError):
        remove(actor, moderator())
    assert fresh(target).role == "client"


def test_an_administrator_cannot_change_his_own_role():
    actor = admin()
    with pytest.raises(OwnAccountError):
        appoint(actor, actor)
    with pytest.raises(OwnAccountError):
        remove(actor, actor)
    assert fresh(actor).role == "admin"


def test_only_an_active_verified_account_is_appointed():
    actor = admin()
    for target in (UserFactory(), UserFactory(verified=True, is_active=False)):
        with pytest.raises(AccountNotEligibleError):
            appoint(actor, target)
    gone = UserFactory(verified=True)
    anonymize_account(gone)
    with pytest.raises(AccountAnonymizedError):
        appoint(actor, gone)
    assert not AuditEntry.objects.exists()


def test_a_suspended_member_can_still_be_demoted():
    target = moderator(is_active=False)
    remove(admin(), target)
    assert fresh(target).role == "client"


def test_a_public_role_is_not_a_team_role():
    with pytest.raises(ValueError, match="rôle"):
        appoint(admin(), UserFactory(verified=True), User.Role.PRO)


def test_removing_someone_outside_the_team_is_not_found():
    with pytest.raises(AccountNotFoundError):
        remove(admin(), UserFactory())


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("second_move", ["demote", "remove"])
def test_two_administrators_demoting_each_other_leave_one(monkeypatch, second_move):
    first, second = admin(), admin()
    monkeypatch.setattr(team_services, "_lock_accounts", meeting(team_services._lock_accounts))
    other = (
        (lambda: appoint(second, first))
        if second_move == "demote"
        else (lambda: remove(second, first))
    )

    outcomes = together(lambda: appoint(first, second), other)

    names = sorted(type(item).__name__ for item in outcomes)
    assert names == ["TeamForbiddenError", "User"]
    assert User.objects.filter(role=User.Role.ADMIN, is_active=True).count() == 1


def test_the_last_administrator_cannot_delete_his_account(api_client):
    boss = admin()
    api_client.force_authenticate(boss)

    refused = api_client.delete("/api/v1/me/")

    assert (refused.status_code, refused.json()["code"]) == (409, "last_admin")
    assert fresh(boss).is_active
    admin()
    assert api_client.delete("/api/v1/me/").status_code == 204


# ------------------------------------------------------------------------------- API
def test_the_api_lists_appoints_changes_and_removes(api_client, django_assert_num_queries):
    actor = admin(phone="+224622000001", full_name="Aïssatou")
    target = UserFactory(phone="+224622000002", verified=True)
    api_client.force_authenticate(actor)

    put = api_client.put(f"{TEAM}{target.pk}/", {"role": "moderator", "reason": "x"}, format="json")
    assert (put.status_code, put.json()["role"]) == (200, "moderator")
    for _ in range(3):
        moderator()
    with django_assert_num_queries(1):
        listed = api_client.get(TEAM, {"limit": 2})
    assert listed.status_code == 200
    first = listed.json()["results"][0]
    assert set(first) == {"id", "role", "name", "phone_hint", "is_active"}
    assert listed.json()["next"]
    assert "622000" not in listed.content.decode()

    gone = api_client.post(f"{TEAM}{target.pk}/remove/", {"reason": "y"}, format="json")
    assert (gone.status_code, gone.json()["role"]) == (200, "client")


@pytest.mark.parametrize(
    "body", [{}, {"role": "moderator"}, {"role": "client", "reason": "x"}, {"reason": "x"}]
)
def test_the_api_refuses_an_invalid_appointment(api_client, body):
    api_client.force_authenticate(admin())
    target = UserFactory(verified=True)
    response = api_client.put(f"{TEAM}{target.pk}/", body, format="json")
    assert response.status_code == 400
    assert fresh(target).role == "client"


def test_the_team_api_is_for_administrators(api_client):
    url = f"{TEAM}{UserFactory().pk}/"
    assert api_client.get(TEAM).status_code == 401
    api_client.force_authenticate(moderator())
    assert api_client.get(TEAM).status_code == 403
    assert api_client.put(url, {"role": "admin", "reason": "x"}, format="json").status_code == 403
    assert api_client.post(f"{url}remove/", {"reason": "x"}, format="json").status_code == 403


def test_naming_an_ambassador_logs_the_account_out(api_client, sms_outbox):
    """Changement de rôle public -> ambassadeur : appareils révoqués, une seule fois."""
    user = UserFactory(phone=PHONE, verified=True)
    actor = admin()
    tokens = login(api_client, sms_outbox)

    ambassador_services.grant_ambassador(actor, user)

    assert list_devices(api_client, tokens["access"]).status_code == 401
    assert refresh(api_client, tokens["refresh"]).status_code == 401

    tokens = login(api_client, sms_outbox)
    ambassador_services.grant_ambassador(actor, fresh(user))

    assert list_devices(api_client, tokens["access"]).status_code == 200
    assert refresh(api_client, tokens["refresh"]).status_code == 200


# ------------------------------------------------------------- superutilisateurs (revue QA m2)
def superuser_acts(boss):
    url = f"/api/v1/backoffice/accounts/{boss.pk}/"
    return [
        ("post", f"{url}suspend/", {"reason": "x"}),
        ("put", f"{TEAM}{boss.pk}/", {"role": "moderator", "reason": "x"}),
        ("post", f"{TEAM}{boss.pk}/remove/", {"reason": "x"}),
        ("post", f"{url}reactivate/", {"reason": "x"}),
    ]


@pytest.mark.parametrize("index", range(4))
def test_an_ordinary_administrator_does_not_touch_a_superuser(api_client, index):
    boss = admin(is_superuser=True, is_active=index != 3)
    api_client.force_authenticate(admin())
    method, url, body = superuser_acts(boss)[index]

    response = getattr(api_client, method)(url, body, format="json")

    assert (response.status_code, response.json()["code"]) == (403, "superuser_required")
    found = fresh(boss)
    assert (found.role, found.is_superuser, found.is_active) == ("admin", True, index != 3)
    assert not AuditEntry.objects.exists()


@pytest.mark.parametrize("index", range(4))
def test_a_superuser_does(api_client, index):
    boss = admin(is_superuser=True, is_active=index != 3)
    api_client.force_authenticate(admin(is_superuser=True))
    method, url, body = superuser_acts(boss)[index]

    assert getattr(api_client, method)(url, body, format="json").status_code == 200
