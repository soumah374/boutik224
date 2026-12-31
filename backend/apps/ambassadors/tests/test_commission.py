"""Commission sur les inscriptions actives (F-102)."""

import subprocess
import sys
from datetime import timedelta

import pytest
from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from freezegun import freeze_time

from apps.accounts.services import anonymize_account
from apps.ambassadors import events, services
from apps.ambassadors.errors import CommissionUnpricedError, InvalidCommissionTransitionError
from apps.ambassadors.models import Commission, CommissionRate, FieldVisit
from apps.core.models import OutboxEvent
from apps.shops import services as shop_services

from .factories import SHOP_POSITION, activate, make_admin, make_ambassador, make_shop, refer

pytestmark = pytest.mark.django_db

Status = Commission.Status


def deliver() -> None:
    """Rejoue TOUS les événements de vitrine publiés (livraison au moins une fois)."""
    for event in OutboxEvent.objects.filter(event_type="shop.status_changed").order_by("id"):
        events.on_shop_status_changed(str(event.pk), event.payload)


def rate(amount: int, days_ago: int = 1) -> CommissionRate:
    return CommissionRate.objects.create(
        amount=amount, effective_from=timezone.now() - timedelta(days=days_ago)
    )


def referred(visited: bool = True):
    shop = make_shop()
    ambassador = make_ambassador()
    refer(ambassador, shop)
    if visited:
        services.record_field_visit(ambassador.user, shop.pk, location=SHOP_POSITION)
    return shop


def visit(shop, visitor=None) -> None:
    owner = shop.ambassador_registration.ambassador.user
    services.record_field_visit(visitor or owner, shop.pk, location=SHOP_POSITION)


def earned(amount: int | None = 1000) -> Commission:
    if amount:
        rate(amount)
    activate(referred())
    deliver()
    return Commission.objects.get()


def test_nothing_is_due_before_the_shop_is_active():
    rate(1000)
    referred()
    deliver()
    assert not Commission.objects.exists()


def test_activation_makes_the_commission_due_once():
    rate(1000, days_ago=10)
    rate(2000, days_ago=1)
    rate(9000, days_ago=-1)  # pas encore en vigueur
    shop = referred()
    activate(shop)
    deliver()
    deliver()
    shop_services.suspend_shop(shop.pk)
    shop_services.reinstate_shop(shop.pk)
    deliver()
    commission = Commission.objects.get()
    assert (commission.status, commission.amount) == (Status.DUE, 2000)
    shop.refresh_from_db()
    assert commission.earned_at == shop.activated_at


# ---------------------------------------- visite exigée (décision du 2026-12-30)
def test_nothing_is_due_without_a_visit_of_the_ambassador():
    rate(1000)
    shop = referred(visited=False)
    activate(shop)
    deliver()
    visit(shop, make_admin())  # l'équipe vérifie, mais ce n'est pas le travail de l'ambassadeur
    deliver()
    assert not Commission.objects.exists()


def test_a_visit_after_the_activation_makes_the_commission_due_once():
    rate(1000, days_ago=10)
    shop = referred(visited=False)
    with freeze_time(timezone.now() - timedelta(days=5)):
        activate(shop)
        deliver()
    rate(2000, days_ago=1)

    visit(shop)
    visit(shop)
    deliver()

    commission = Commission.objects.get()
    assert commission.amount == 2000  # barème du jour où les deux conditions sont réunies
    assert commission.earned_at == FieldVisit.objects.get().visited_at


def test_the_first_visit_counts_not_the_last():
    shop = referred(visited=False)
    with freeze_time(timezone.now() - timedelta(days=5)):
        visit(shop)
        first = timezone.now()
    with freeze_time(timezone.now() - timedelta(days=3)):
        activate(shop)
        activated = timezone.now()
    visit(shop)
    deliver()

    assert first < activated
    assert Commission.objects.get().earned_at == activated


def test_visiting_a_suspended_shop_waits_for_its_return():
    shop = referred(visited=False)
    activate(shop)
    deliver()
    shop_services.suspend_shop(shop.pk)
    visit(shop)
    assert not Commission.objects.exists()

    shop_services.reinstate_shop(shop.pk)
    deliver()

    assert Commission.objects.count() == 1


def test_a_late_activation_event_opens_nothing_on_a_suspended_shop():
    shop = referred()
    activate(shop)
    shop_services.suspend_shop(shop.pk)
    deliver()  # l'activation n'est livrée qu'après la suspension
    assert not Commission.objects.exists()

    shop_services.reinstate_shop(shop.pk)
    deliver()

    assert Commission.objects.count() == 1


def test_a_badge_removed_by_the_team_blocks_the_commission():
    """Visite de complaisance constatée avant l'activation : elle ne rapporte rien."""
    shop = referred()
    services.revoke_field_verification(make_admin(), shop.pk)
    activate(shop)
    deliver()
    assert not Commission.objects.exists()

    visit(shop, make_admin())  # l'équipe rétablit la confiance

    assert Commission.objects.count() == 1


# ------------------------------------ compte de l'ambassadeur supprimé (décision du 2026-12-30)
def test_an_ambassador_who_left_earns_nothing_more():
    before, after = referred(), referred()
    activate(before)
    deliver()
    for shop in (before, after):
        anonymize_account(shop.ambassador_registration.ambassador.user)

    activate(after)
    deliver()
    visit(after, make_admin())

    assert Commission.objects.get().registration.shop_id == before.pk  # l'ancienne reste due
    assert Commission.objects.get().status == Status.DUE


def test_a_disabled_code_keeps_what_was_started():
    shop = referred()
    profile = shop.ambassador_registration.ambassador
    services.set_ambassador_active(make_admin(), profile.pk, False)
    activate(shop)
    deliver()
    assert Commission.objects.count() == 1


def test_a_shop_without_ambassador_earns_nothing():
    activate(make_shop())
    deliver()
    assert not Commission.objects.exists()


def test_without_a_rate_the_amount_waits_then_is_priced_by_an_administrator():
    commission = earned(amount=None)
    assert (commission.status, commission.amount) == (Status.DUE, None)
    admin = make_admin()
    with pytest.raises(CommissionUnpricedError):
        services.price_commission(admin, commission.pk)
    with pytest.raises(CommissionUnpricedError):
        services.mark_commission_paid(admin, commission.pk)
    rate(1500, days_ago=0)
    assert services.price_commission(admin, commission.pk).amount == 1500
    rate(7000, days_ago=0)
    assert services.price_commission(admin, commission.pk).amount == 1500  # figé


@pytest.mark.parametrize(
    ("source", "target", "allowed"),
    [
        (Status.DUE, Status.PAID, True),
        (Status.DUE, Status.CANCELLED, True),
        (Status.PAID, Status.CANCELLED, False),
        (Status.PAID, Status.DUE, False),
        (Status.PAID, Status.PAID, False),
        (Status.CANCELLED, Status.PAID, False),
        (Status.CANCELLED, Status.DUE, False),
        (Status.DUE, Status.DUE, False),
    ],
)
def test_state_machine(source, target, allowed):
    commission = earned()
    Commission.objects.filter(pk=commission.pk).update(status=source)
    commission.refresh_from_db()
    if allowed:
        commission.transition_to(target)
        commission.refresh_from_db()
        assert commission.status == target
        stamp = commission.paid_at if target == Status.PAID else commission.cancelled_at
        assert stamp is not None
    else:
        with pytest.raises(InvalidCommissionTransitionError):
            commission.transition_to(target)


def test_paid_and_cancelled_are_administrator_decisions():
    commission = earned()
    ambassador = commission.registration.ambassador
    for action in (services.mark_commission_paid, services.cancel_commission):
        with pytest.raises(Exception) as error:
            action(ambassador.user, commission.pk)
        assert error.value.code == "permission_denied"
    assert services.mark_commission_paid(make_admin(), commission.pk).status == Status.PAID


def test_the_database_allows_one_commission_per_registration():
    commission = earned()
    with pytest.raises(IntegrityError), transaction.atomic():
        Commission.objects.create(registration=commission.registration, earned_at=timezone.now())


def test_an_event_about_a_shop_never_activated_is_ignored():
    shop = referred()
    events.on_shop_status_changed(
        "x", {"shop_id": shop.pk, "from": "phone_verified", "to": "active"}
    )
    assert not Commission.objects.exists()


_PROBE = """
import django
django.setup()
from apps.core.events import handlers_for
print([f"{h.__module__}.{h.__name__}" for h in handlers_for("shop.status_changed")])
"""


def test_the_consumer_is_registered_at_startup():
    # Processus neuf : d'autres tests vident le registre du processus de test.
    done = subprocess.run(  # noqa: S603 - interpréteur courant, code constant
        [sys.executable, "-c", _PROBE],
        cwd=settings.BASE_DIR,
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    assert "apps.ambassadors.events.on_shop_status_changed" in done.stdout
