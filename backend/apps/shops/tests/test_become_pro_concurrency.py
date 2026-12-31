"""BE-068 : créations simultanées et changements d'état du compte (vraie base, fils)."""

import pytest
from django.db import transaction

from apps.accounts import services as account_services
from apps.accounts import team_services
from apps.accounts.errors import AccountDisabledError
from apps.accounts.models import User
from apps.accounts.tests.factories import UserFactory
from apps.core.models import AuditEntry
from apps.payments.tests.threads import meeting, together
from apps.shops import services
from apps.shops.errors import NotProfessionalError, ShopAlreadyExistsError
from apps.shops.models import Shop

from .test_account_closure_concurrency import outcome_of
from .test_realizations_concurrency import in_thread

pytestmark = pytest.mark.django_db(transaction=True)


def administrator():
    return UserFactory(role=User.Role.ADMIN, is_staff=True, verified=True)


def create(user_id):
    return services.create_shop(User.objects.get(pk=user_id), name="Atelier")


def suspend(actor, user_id):
    team_services.suspend_account(actor, user_id, reason="x")


def appoint_ambassador(actor, user_id):
    account_services.make_ambassador(user_id)


def appoint_to_team(actor, user_id):
    team_services.set_team_role(actor, user_id, User.Role.MODERATOR, reason="x")


def test_two_simultaneous_creations_give_one_shop(monkeypatch):
    user = UserFactory(verified=True)
    monkeypatch.setattr(services, "_insert_shop", meeting(services._insert_shop))

    outcomes = together(lambda: create(user.pk), lambda: create(user.pk))

    assert sorted(type(item).__name__ for item in outcomes) == ["Shop", "ShopAlreadyExistsError"]
    assert Shop.objects.count() == 1
    assert User.objects.get(pk=user.pk).role == User.Role.PRO
    assert AuditEntry.objects.filter(action="account.became_pro").count() == 1


@pytest.mark.parametrize(
    ("change", "code", "role"),
    [
        (suspend, AccountDisabledError.code, User.Role.CLIENT),
        (appoint_ambassador, NotProfessionalError.code, User.Role.AMBASSADOR),
        (appoint_to_team, NotProfessionalError.code, User.Role.MODERATOR),
    ],
)
def test_a_creation_waits_for_the_change_in_progress_and_is_refused(change, code, role):
    actor, user = administrator(), UserFactory(verified=True)
    stale = User.objects.get(pk=user.pk)
    results, run = outcome_of(lambda: services.create_shop(stale, name="Atelier"))

    with transaction.atomic():
        change(actor, user.pk)
        thread = in_thread(run)
        thread.join(timeout=1)
        assert thread.is_alive(), "la création n'a pas attendu le changement en cours"
    thread.join(timeout=10)

    assert results == [code]
    assert User.objects.get(pk=user.pk).role == role
    assert not Shop.objects.exists()


@pytest.mark.parametrize(
    ("change", "role", "active"),
    [
        (suspend, User.Role.PRO, False),
        (appoint_ambassador, User.Role.PRO, True),
        (appoint_to_team, User.Role.MODERATOR, True),
    ],
)
def test_a_change_waits_for_the_creation_in_progress(change, role, active):
    actor, user = administrator(), UserFactory(verified=True)
    results, run = outcome_of(lambda: change(actor, user.pk))

    with transaction.atomic():
        create(user.pk)
        thread = in_thread(run)
        thread.join(timeout=1)
        assert thread.is_alive(), "le changement n'a pas attendu la création en cours"
    thread.join(timeout=10)

    assert results == ["done"]
    after = User.objects.get(pk=user.pk)
    assert (after.role, after.is_active) == (role, active)
    assert Shop.objects.filter(owner=after).count() == 1


def test_a_second_creation_after_a_committed_one_is_refused():
    user = UserFactory(verified=True)
    create(user.pk)
    with pytest.raises(ShopAlreadyExistsError):
        create(user.pk)
