"""BE-067-b (revue QA, M1 et m2) : la fiche enregistrée est verrouillée avec les comptes et dans
l'ordre des services, puis relue ; seul un administrateur prend ce verrou."""

import threading

import pytest
from django.db import connection, transaction
from django.db.utils import OperationalError

from apps.accounts import team_services
from apps.accounts.models import User
from apps.shops.tests.test_realizations_concurrency import in_thread

from .factories import UserFactory
from .test_admin_guards import actions, fresh, logged, team_user, url
from .test_admin_stale_role import opened, save


def is_locked(user) -> bool:
    """Vrai si une autre connexion tient le verrou du compte."""
    found: list[bool] = []

    def probe():
        try:
            with transaction.atomic():
                User.objects.select_for_update(nowait=True).get(pk=user.pk)
            found.append(False)
        except OperationalError:
            found.append(True)

    in_thread(probe).join(timeout=20)
    return found[0]


@pytest.mark.django_db(transaction=True)
def test_the_lock_covers_the_actor_the_target_and_the_active_admins():
    other_admin, actor, target = team_user(), team_user(), UserFactory()
    bystander = UserFactory()

    with transaction.atomic():
        team_services.lock_for_account_edit(actor.pk, target.pk)
        held = [is_locked(each) for each in (actor, target, other_admin, bystander)]

    assert held == [True, True, True, False]


@pytest.mark.django_db(transaction=True)
def test_the_lock_is_taken_in_the_order_of_the_identifiers():
    """Ordre commun à toutes les écritures sur les comptes : sans lui, deux écritures croisées
    s'interbloquent."""
    first, actor, target = team_user(), team_user(), UserFactory()
    holding, release = threading.Event(), threading.Event()

    def hold_first():
        with transaction.atomic():
            User.objects.select_for_update().get(pk=first.pk)
            holding.set()
            release.wait(timeout=20)

    def edit():
        with transaction.atomic():
            team_services.lock_for_account_edit(actor.pk, target.pk)

    holder = in_thread(hold_first)
    assert holding.wait(timeout=10)
    editor = in_thread(edit)
    editor.join(timeout=1)
    try:
        assert editor.is_alive()  # attend le premier compte
        assert [is_locked(actor), is_locked(target)] == [False, False]
    finally:
        release.set()
        holder.join(timeout=20)
        editor.join(timeout=20)
        connection.close()


def suspend_just_before_the_lock(monkeypatch, target) -> None:
    """Suspension validée entre le premier chargement de la fiche et la prise du verrou."""
    colleague = team_user()
    lock = team_services.lock_for_account_edit

    def late_lock(actor_id, user_id):
        in_thread(
            lambda: team_services.suspend_account(colleague, target.pk, reason="Fraude.")
        ).join(timeout=20)
        lock(actor_id, user_id)

    monkeypatch.setattr(team_services, "lock_for_account_edit", late_lock)


@pytest.mark.django_db(transaction=True)
def test_a_suspension_committed_before_the_lock_is_seen(monkeypatch):
    """La case modifiée est comparée à l'état relu sous verrou : sans relecture, l'envoi serait
    accepté comme un succès."""
    target, client = UserFactory(verified=True), logged(team_user())
    page = {key: value for key, value in opened(client, target).items() if key != "is_active"}
    suspend_just_before_the_lock(monkeypatch, target)

    response = save(client, target, page, full_name="Nom", team_reason="Fraude.")

    assert response.status_code == 200
    assert "vient de changer" in response.content.decode()
    assert (fresh(target).is_active, fresh(target).full_name) == (False, "")
    assert actions() == ["account.suspended"]


@pytest.mark.django_db
def test_someone_who_is_not_an_administrator_takes_no_lock(monkeypatch):
    target, client = UserFactory(), logged(team_user(User.Role.MODERATOR))
    taken: list[tuple[int, int]] = []
    monkeypatch.setattr(team_services, "lock_for_account_edit", lambda *ids: taken.append(ids))

    assert client.post(url("change", target.pk), {}).status_code == 403
    assert taken == []
