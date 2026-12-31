"""BE-067-b : une fiche périmée de l'admin Django n'écrit que ce que l'administrateur a modifié.

La fiche renvoyée est celle qui a été affichée, champs cachés compris, comme un navigateur.
"""

import threading
from typing import Any

import pytest
from django.contrib.auth.models import Group, Permission

from apps.accounts import admin as accounts_admin
from apps.accounts import services, team_services
from apps.accounts.models import User
from apps.core.models import AuditEntry
from apps.shops.tests.test_realizations_concurrency import in_thread

from .factories import UserFactory
from .test_admin_guards import actions, fresh, logged, team_user, url
from .test_admin_stale_role import _Form, opened, save, shown

pytestmark = pytest.mark.django_db

STATE_CHANGED = "L&#x27;état de ce compte vient de changer"
FIELD_CHANGED = "a changé depuis l&#x27;ouverture de la fiche"
RELOAD = "Rechargez la fiche"
OTHER_PHONE = "+224622000099"


def submit(client, target, page: dict[str, Any], **changes):
    """Comme `save` ; `None` retire le champ, comme une case décochée."""
    data = {**page, **changes}
    return client.post(
        url("change", target.pk), {key: value for key, value in data.items() if value is not None}
    )


def opened_own(client, actor) -> dict[str, Any]:
    """Sa propre fiche : le rôle y est en lecture seule, `shown` ne convient pas."""
    parser = _Form()
    parser.feed(client.get(url("change", actor.pk)).content.decode())
    assert "language" in parser.data, "formulaire non lu"
    return parser.data


def suspend(target) -> None:
    team_services.suspend_account(team_user(), target.pk, reason="Fraude.")


def reactivate(target) -> None:
    team_services.reactivate_account(team_user(), target.pk, reason="Erreur.")


def assert_refused(response, message: str) -> None:
    assert response.status_code == 200, response.status_code
    body = response.content.decode()
    assert message in body and RELOAD in body


# ------------------------------------------------------------------------- état du compte
def test_a_stale_page_saved_for_another_field_keeps_the_suspension():
    target, client = UserFactory(verified=True), logged(team_user())
    page = opened(client, target)
    suspend(target)

    response = save(client, target, page, full_name="Nom corrigé")

    assert response.status_code == 302, response.content
    assert (fresh(target).is_active, fresh(target).full_name) == (False, "Nom corrigé")
    assert actions() == ["account.suspended", "account.edited"]
    assert AuditEntry.objects.get(action="account.edited").details == {"fields": ["full_name"]}


def test_a_stale_page_saved_for_another_field_keeps_the_reactivation():
    target, client = UserFactory(verified=True), logged(team_user())
    suspend(target)
    page = opened(client, target)
    reactivate(target)

    response = save(client, target, page, full_name="Nom")

    assert response.status_code == 302, response.content
    assert (fresh(target).is_active, fresh(target).full_name) == (True, "Nom")
    assert actions() == ["account.suspended", "account.reactivated", "account.edited"]


def test_unticking_a_page_opened_before_a_suspension_is_refused():
    target, client = UserFactory(verified=True), logged(team_user())
    page = opened(client, target)
    suspend(target)

    response = submit(client, target, page, is_active=None, full_name="Nom", team_reason="x")

    assert_refused(response, STATE_CHANGED)
    assert (fresh(target).is_active, fresh(target).full_name) == (False, "")
    assert actions() == ["account.suspended"]
    again = submit(client, target, shown(response))  # renvoyée telle quelle : refusée aussi
    assert_refused(again, STATE_CHANGED)


def test_ticking_a_page_opened_before_a_reactivation_is_refused():
    target, client = UserFactory(verified=True), logged(team_user())
    suspend(target)
    page = opened(client, target)
    reactivate(target)

    response = submit(client, target, page, is_active="on", full_name="Nom", team_reason="x")

    assert_refused(response, STATE_CHANGED)
    assert (fresh(target).is_active, fresh(target).full_name) == (True, "")
    assert actions() == ["account.suspended", "account.reactivated"]


def test_a_state_changed_on_a_fresh_page_is_applied_even_after_another_error():
    target, client = UserFactory(verified=True), logged(team_user())
    refused = submit(client, target, opened(client, target), is_active=None)
    assert refused.status_code == 200  # motif manquant

    response = submit(client, target, shown(refused), team_reason="Fraude.")

    assert response.status_code == 302, response.content
    assert not fresh(target).is_active
    again = submit(client, target, opened(client, target), is_active="on", team_reason="Erreur.")
    assert again.status_code == 302 and fresh(target).is_active


@pytest.mark.parametrize("forged", ["0", "1", "", "<x>", None])
def test_a_forged_displayed_state_opens_nothing(forged):
    target, actor = UserFactory(verified=True), team_user()
    client = logged(actor)
    page = opened(client, target)

    response = submit(client, target, page, is_active=None, displayed_is_active=forged)

    assert response.status_code < 500
    assert fresh(target).is_active and actions() == []  # jamais sans motif
    own = opened_own(client, actor)
    mine = submit(client, actor, own, is_active=None, displayed_is_active=forged, team_reason="x")
    assert mine.status_code < 500 and fresh(actor).is_active
    boss = team_user(superuser=True)
    theirs = submit(client, boss, page, is_active=None, displayed_is_active=forged)
    assert theirs.status_code == 403 and fresh(boss).is_active
    outsider = logged(team_user(User.Role.MODERATOR))
    other = submit(outsider, target, page, is_active=None, displayed_is_active=forged)
    assert other.status_code == 403 and fresh(target).is_active


# --------------------------------------------------------------------------- autres champs
def test_a_name_changed_by_the_person_is_kept():
    target, client = UserFactory(verified=True), logged(team_user())
    page = opened(client, target)
    services.update_profile(fresh(target), {"full_name": "Mariama"})

    assert save(client, target, page).status_code == 302

    assert fresh(target).full_name == "Mariama"
    assert actions() == []


def test_a_name_changed_on_both_sides_is_refused():
    target, client = UserFactory(verified=True), logged(team_user())
    page = opened(client, target)
    services.update_profile(fresh(target), {"full_name": "Mariama"})

    response = save(client, target, page, full_name="Autre nom")

    assert_refused(response, FIELD_CHANGED)
    assert fresh(target).full_name == "Mariama"
    assert actions() == []


def test_the_same_name_typed_on_both_sides_is_accepted():
    target, client = UserFactory(verified=True), logged(team_user())
    page = opened(client, target)
    services.update_profile(fresh(target), {"full_name": "Mariama"})

    assert save(client, target, page, full_name="Mariama").status_code == 302
    assert actions() == []


def test_a_stale_page_does_not_bring_back_the_name_of_a_deleted_account():
    target, client = UserFactory(verified=True, full_name="Mariama"), logged(team_user())
    page = opened(client, target)
    services.anonymize_account(fresh(target))

    response = save(client, target, page)

    assert response.status_code == 302, response.content
    assert fresh(target).full_name == ""


def test_a_number_corrected_by_a_colleague_is_kept():
    target, client = UserFactory(verified=True), logged(team_user())
    page = opened(client, target)
    colleague = logged(team_user())
    assert save(colleague, target, opened(colleague, target), phone=OTHER_PHONE).status_code == 302

    response = save(client, target, page, full_name="Nom")

    assert response.status_code == 302, response.content
    assert (fresh(target).phone, fresh(target).full_name) == (OTHER_PHONE, "Nom")
    refused = save(client, target, page, phone="+224622000098")
    assert_refused(refused, FIELD_CHANGED)
    assert fresh(target).phone == OTHER_PHONE


# ------------------------------------------------------------------------ groupes et droits
def rights_of(user) -> tuple[list[str], int]:
    member = fresh(user)
    return [group.name for group in member.groups.all()], member.user_permissions.count()


def member_with_rights():
    member = team_user(User.Role.MODERATOR)
    member.groups.add(Group.objects.create(name="support"))
    return member


def test_rights_removed_meanwhile_are_not_given_back():
    member, client = member_with_rights(), logged(team_user())
    page = opened(client, member)
    fresh(member).groups.clear()
    fresh(member).user_permissions.clear()

    response = save(client, member, page, full_name="Nom")

    assert response.status_code == 302, response.content
    assert rights_of(member) == ([], 0)
    assert AuditEntry.objects.get(action="account.edited").details == {"fields": ["full_name"]}


@pytest.mark.parametrize("field", ["groups", "user_permissions"])
def test_rights_changed_on_both_sides_are_refused(field):
    member, client = member_with_rights(), logged(team_user())
    page = opened(client, member)
    fresh(member).groups.clear()
    fresh(member).user_permissions.clear()
    if field == "groups":
        extra = str(Group.objects.create(name="other").pk)
    else:  # une permission que la fiche n'affichait pas comme choisie
        extra = str(Permission.objects.exclude(pk__in=page[field]).values_list("pk", flat=True)[0])

    response = save(client, member, page, **{field: [*page[field], extra]})

    assert response.status_code == 200
    assert RELOAD in response.content.decode()
    assert rights_of(member) == ([], 0)


def test_rights_changed_on_a_fresh_page_are_applied():
    member, client = team_user(User.Role.MODERATOR), logged(team_user())
    group = Group.objects.create(name="support")

    response = save(client, member, opened(client, member), groups=[str(group.pk)])

    assert response.status_code == 302, response.content
    assert rights_of(member)[0] == ["support"]


def test_rights_given_after_an_appointment_survive_a_page_opened_before():
    target, client = UserFactory(verified=True), logged(team_user())
    page = opened(client, target)
    team_services.set_team_role(team_user(), target.pk, User.Role.MODERATOR, reason="Arrivée")
    fresh(target).groups.add(Group.objects.create(name="support"))

    response = save(client, target, page, full_name="Nom")

    assert response.status_code == 302, response.content
    assert rights_of(target)[0] == ["support"]


# ----------------------------------------------------------------------------- concurrence
@pytest.mark.django_db(transaction=True)
def test_a_suspension_waits_for_the_page_being_saved(monkeypatch):
    """Entre le contrôle de la fiche et son écriture, l'état du compte ne change pas."""
    target, client = UserFactory(verified=True), logged(team_user())
    colleague = team_user()
    page = opened(client, target)
    checked = accounts_admin.UserChangeForm.clean
    done = threading.Event()
    threads: list[threading.Thread] = []
    passed_early: list[bool] = []

    def suspend_meanwhile():
        team_services.suspend_account(colleague, target.pk, reason="Fraude.")
        done.set()

    def clean(form):
        cleaned = checked(form)
        threads.append(in_thread(suspend_meanwhile))
        passed_early.append(done.wait(timeout=1))
        return cleaned

    monkeypatch.setattr(accounts_admin.UserChangeForm, "clean", clean)

    response = save(client, target, page, full_name="Nom")
    threads[0].join(timeout=30)

    assert response.status_code == 302
    assert passed_early == [False]
    assert (fresh(target).is_active, fresh(target).full_name) == (False, "Nom")


@pytest.mark.django_db(transaction=True)
def test_a_post_on_the_history_page_does_not_fail():
    """Cette page charge aussi le compte, hors transaction : aucun verrou à y prendre."""
    target, client = UserFactory(verified=True), logged(team_user())

    assert client.post(url("history", target.pk)).status_code == 200


def test_a_redisplayed_page_does_not_empty_rights_it_no_longer_shows():
    """Après une erreur, un membre retiré n'a plus ses droits à l'écran : renommé ensuite dans
    l'équipe, l'envoi de cette fiche ne les vide pas."""
    member, client = member_with_rights(), logged(team_user())
    group = fresh(member).groups.get()
    page = opened(client, member)
    team_services.remove_from_team(team_user(), member.pk, reason="Départ")
    refused = submit(client, member, page, is_active=None)  # motif manquant
    assert refused.status_code == 200
    redisplayed = shown(refused)
    assert "groups" not in redisplayed
    team_services.set_team_role(team_user(), member.pk, User.Role.MODERATOR, reason="Retour")
    fresh(member).groups.add(group)

    response = submit(client, member, redisplayed, is_active="on", full_name="Nom")

    assert response.status_code == 302, response.content
    assert rights_of(member)[0] == ["support"]


def redisplayed_after_an_appointment(client, target) -> dict[str, Any]:
    """Fiche d'un compte public, nommé modérateur avant l'envoi, refusé faute de motif."""
    page = opened(client, target)
    team_services.set_team_role(team_user(), target.pk, User.Role.MODERATOR, reason="Arrivée")
    refused = submit(client, target, page, is_active=None)
    assert refused.status_code == 200
    return shown(refused)


def test_a_group_chosen_on_a_redisplayed_page_is_applied():
    target, client = UserFactory(verified=True), logged(team_user())
    group = Group.objects.create(name="support")
    page = redisplayed_after_an_appointment(client, target)

    response = submit(client, target, page, groups=[str(group.pk)], is_active="on")

    assert response.status_code == 302, response.content
    assert rights_of(target)[0] == ["support"]


def test_a_redisplayed_page_left_alone_keeps_the_groups_given_meanwhile():
    target, client = UserFactory(verified=True), logged(team_user())
    page = redisplayed_after_an_appointment(client, target)
    fresh(target).groups.add(Group.objects.create(name="support"))

    response = submit(client, target, page, is_active="on", full_name="Nom")

    assert response.status_code == 302, response.content
    assert rights_of(target)[0] == ["support"]
