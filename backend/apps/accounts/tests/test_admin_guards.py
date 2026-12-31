"""L'admin Django ne contourne ni les règles des comptes ni le journal (BE-067)."""

import pytest
from django.contrib.auth.models import Group, Permission
from django.core.management import call_command
from django.test import Client
from django.urls import reverse

from apps.accounts.models import Device, User
from apps.accounts.services import anonymize_account
from apps.core.models import AuditEntry

from .factories import UserFactory

pytestmark = pytest.mark.django_db


def team_user(role=User.Role.ADMIN, *, superuser=False, perms=True):
    user = UserFactory(role=role, is_staff=True, is_superuser=superuser, verified=True)
    if perms and not superuser:
        user.user_permissions.set(
            Permission.objects.filter(content_type__app_label__in=["accounts", "auth"])
        )
    return User.objects.get(pk=user.pk)


def logged(user) -> Client:
    client = Client()
    client.force_login(user)
    return client


def url(name, *args):
    return reverse(f"admin:accounts_user_{name}", args=args)


def change(client, target, **changes):
    data = {
        "phone": target.phone,
        "role": target.role,
        "language": "fr",
        "full_name": target.full_name,
        "date_joined_0": "2026-01-01",
        "date_joined_1": "10:00:00",
        "team_reason": "",
    }
    if target.is_active:
        data["is_active"] = "on"
    data.update(changes)
    return client.post(url("change", target.pk), {k: v for k, v in data.items() if v is not None})


def fresh(user):
    return User.objects.get(pk=user.pk)


def actions():
    return list(AuditEntry.objects.order_by("pk").values_list("action", flat=True))


def open_device(user):
    return Device.objects.create(user=user, device_id="0b6f3c1e-8a52-4d0a-9c1b-2f7e5a4d9c11")


def test_unticking_active_is_a_journalled_suspension():
    target = UserFactory()
    device = open_device(target)

    response = change(logged(team_user()), target, is_active=None, team_reason="Fraude.")

    assert response.status_code == 302
    assert not fresh(target).is_active
    device.refresh_from_db()
    assert device.revoked_at is not None
    assert actions() == ["account.suspended"]


@pytest.mark.parametrize("changes", [{"is_active": None}, {"role": "moderator"}])
def test_suspension_and_team_roles_need_a_reason(changes):
    target = UserFactory(verified=True)
    response = change(logged(team_user()), target, **changes)
    assert response.status_code == 200 and "motif" in response.content.decode().lower()
    assert (fresh(target).is_active, fresh(target).role) == (True, "client")
    assert actions() == []


def test_an_appointment_sets_the_flags_and_ignores_the_rights_of_the_form():
    target = UserFactory(verified=True)
    group = Group.objects.create(name="support")

    response = change(
        logged(team_user()), target, role="moderator", team_reason="Renfort.", groups=[group.pk]
    )

    assert response.status_code == 302
    found = fresh(target)
    assert (found.role, found.is_staff, found.is_superuser) == ("moderator", True, False)
    assert not found.groups.exists()
    assert actions() == ["team.appointed"]


def test_a_refused_appointment_is_a_message_not_a_crash():
    target = UserFactory()  # numéro non vérifié

    response = change(logged(team_user()), target, role="admin", team_reason="x")

    assert response.status_code == 302
    assert fresh(target).role == "client" and actions() == []


def test_a_public_role_change_revokes_devices_and_is_journalled():
    target = UserFactory()
    device = open_device(target)

    change(logged(team_user()), target, role="pro")

    device.refresh_from_db()
    assert fresh(target).role == "pro" and device.revoked_at is not None
    assert actions() == ["account.role_changed"]


def test_profile_edits_are_journalled_by_field_name_only():
    target = UserFactory(full_name="Mariama")

    change(logged(team_user()), target, full_name="Fatoumata", phone="622 77 88 99")

    entry = AuditEntry.objects.get()
    assert entry.action == "account.edited"
    assert entry.details == {"fields": ["full_name", "phone"]}


def test_saving_without_change_writes_nothing():
    target = UserFactory()
    assert change(logged(team_user()), target).status_code == 302
    assert actions() == []


def test_flags_cannot_be_forced():
    target = UserFactory()
    change(logged(team_user()), target, is_staff="on", is_superuser="on")
    assert (fresh(target).is_staff, fresh(target).is_superuser) == (False, False)


def test_nobody_edits_his_own_role_activity_or_rights():
    actor = team_user()
    group = Group.objects.create(name="support")

    change(logged(actor), actor, role="client", is_active=None, team_reason="x", groups=[group.pk])

    found = fresh(actor)
    assert (found.role, found.is_active, found.is_staff) == ("admin", True, True)
    assert not found.groups.exists()


def test_a_moderator_with_django_permissions_changes_nothing():
    moderator = team_user(User.Role.MODERATOR)
    client = logged(moderator)
    target = UserFactory()

    assert client.get(url("change", target.pk)).status_code == 200  # consultation
    assert change(client, target, is_active=None, team_reason="x").status_code == 403
    assert client.get(url("add")).status_code == 403
    assert client.post(password_url(target), passwords()).status_code == 403
    assert fresh(target).is_active and actions() == []


def test_only_a_superuser_edits_a_superuser():
    boss = team_user(superuser=True)
    client = logged(team_user())

    assert change(client, boss, is_active=None, team_reason="x").status_code == 403
    assert client.post(password_url(boss), passwords()).status_code == 403
    assert fresh(boss).is_active


def password_url(user):
    return reverse("admin:auth_user_password_change", args=[user.pk])


def passwords():
    secret = "Un-mot-de-passe-long-2027"
    return {"password1": secret, "password2": secret, "usable_password": "true"}


def test_setting_a_password_is_journalled():
    target = team_user(User.Role.MODERATOR)

    response = logged(team_user()).post(password_url(target), passwords())

    assert response.status_code == 302
    assert actions() == ["account.password_set"]
    assert AuditEntry.objects.get().details == {}


def test_accounts_are_never_deleted():
    target = UserFactory()
    client = logged(team_user(superuser=True))

    assert client.post(url("delete", target.pk), {"post": "yes"}).status_code == 403
    client.post(
        url("changelist"),
        {"action": "delete_selected", "_selected_action": [target.pk], "post": "yes"},
    )
    assert User.objects.filter(pk=target.pk).exists()


def add(client, **data):
    return client.post(url("add"), {"phone": "622 12 34 56", "language": "fr", **data})


def test_a_creation_is_journalled():
    assert add(logged(team_user()), role="client").status_code == 302
    assert not User.objects.get_by_natural_key("+224622123456").is_staff
    assert actions() == ["account.created"]


@pytest.mark.parametrize("role", ["moderator", "admin"])
def test_nobody_is_added_straight_into_the_team(role):
    """Numéro pas encore vérifié : même règle que l'API (revue QA m1)."""
    client = logged(team_user())
    before = User.objects.count()

    response = add(client, role=role, team_reason="Arrivée.")

    assert response.status_code == 200
    assert "se connecte une fois" in response.content.decode()
    assert User.objects.count() == before and actions() == []


def test_a_new_number_is_not_appointed_in_the_same_save():
    target = UserFactory(verified=True)

    response = change(
        logged(team_user()), target, role="admin", phone="622 77 88 99", team_reason="x"
    )

    assert response.status_code == 200
    assert (fresh(target).role, fresh(target).is_staff) == ("client", False)
    assert actions() == []


def test_the_first_administrator_is_still_created_from_the_shell(monkeypatch):
    monkeypatch.setenv("DJANGO_SUPERUSER_PASSWORD", "Un-mot-de-passe-long-2027")

    call_command("createsuperuser", interactive=False, phone="622 00 00 01", verbosity=0)

    first = User.objects.get_by_natural_key("+224622000001")
    assert (first.role, first.is_staff, first.is_superuser) == ("admin", True, True)


def test_groups_are_managed_by_administrators_only():
    add = reverse("admin:auth_group_add")
    assert logged(team_user(User.Role.MODERATOR)).post(add, {"name": "a"}).status_code == 403
    assert logged(team_user()).post(add, {"name": "b"}).status_code == 302
    assert list(Group.objects.values_list("name", flat=True)) == ["b"]


def test_a_demotion_is_not_undone_by_the_rights_still_in_the_form():
    target = team_user(perms=False)
    group = Group.objects.create(name="support")
    target.groups.add(group)

    change(logged(team_user()), target, role="moderator", team_reason="x", groups=[group.pk])

    assert fresh(target).role == "moderator" and not fresh(target).groups.exists()


def test_reactivating_and_removing_a_member_go_through_the_services():
    target = team_user(User.Role.MODERATOR, perms=False)
    User.objects.filter(pk=target.pk).update(is_active=False)
    target = fresh(target)
    client = logged(team_user())

    change(client, target, is_active="on", team_reason="Retour.")
    change(client, fresh(target), role="client", team_reason="Départ.")

    found = fresh(target)
    assert (found.is_active, found.role, found.is_staff) == (True, "client", False)
    assert actions() == ["account.reactivated", "team.removed"]


# ---------------------------------------- champs verrouillés, même envoyés à la main (m3)
def rights():
    group = Group.objects.create(name="pouvoirs")
    return group, Permission.objects.get(codename="change_user")


def test_nobody_gives_themselves_groups_or_permissions():
    me = team_user()
    group, permission = rights()
    mine = list(me.user_permissions.all())

    change(logged(me), me, groups=[group.pk], user_permissions=[permission.pk])

    assert not fresh(me).groups.exists()
    assert list(fresh(me).user_permissions.all()) == mine


def test_an_account_outside_the_team_gets_no_right():
    target = UserFactory(verified=True)
    group, permission = rights()

    change(logged(team_user()), target, groups=[group.pk], user_permissions=[permission.pk])

    assert not fresh(target).groups.exists()
    assert not fresh(target).user_permissions.exists()
    assert actions() == []


@pytest.mark.parametrize("sent", [{"phone": "622 12 34 56"}, {"full_name": "x", "role": "pro"}])
def test_an_anonymised_account_takes_no_number_or_role(sent):
    target = UserFactory(verified=True)
    anonymize_account(target)
    before = fresh(target)

    change(logged(team_user()), before, team_reason="x", **sent)

    found = fresh(target)
    assert (found.phone_hash, found.role, found.is_active) == (
        before.phone_hash,
        before.role,
        False,
    )
