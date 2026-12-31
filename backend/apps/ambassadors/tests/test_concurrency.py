"""Verrous sur de vraies transactions : rattachement, activation, visite, scan du QR."""

import threading

import pytest
from django.db import connection, transaction

from apps.accounts.models import User
from apps.accounts.services import anonymize_account
from apps.ambassadors import services
from apps.ambassadors.models import Commission, FieldVisit
from apps.shops import services as shop_services
from apps.trust import services as trust_services
from apps.trust.models import Transaction

from .factories import (
    SHOP_POSITION,
    activate,
    make_admin,
    make_ambassador,
    make_shop,
    refer,
)

pytestmark = pytest.mark.django_db(transaction=True)


def test_an_activation_waits_for_a_referral_in_progress():
    shop = make_shop()
    done = threading.Event()

    def run() -> None:
        try:
            activate(shop)
            done.set()
        finally:
            connection.close()

    with transaction.atomic():
        shop_services.lock_owner_shop(shop.owner_id)
        thread = threading.Thread(target=run)
        thread.start()
        assert not done.wait(0.5)
    thread.join(timeout=10)
    assert done.is_set()


@pytest.mark.parametrize("trigger", ["visit", "event"])
def test_nothing_is_due_when_the_ambassador_is_deleting_the_account(trigger):
    """Le compte est relu sous verrou : une suppression en cours compte déjà."""
    ambassador, shop = make_ambassador(), make_shop()
    refer(ambassador, shop)
    if trigger == "event":
        services.record_field_visit(ambassador.user, shop.pk, location=SHOP_POSITION)
    activate(shop)
    actor = User.objects.get(pk=ambassador.user_id)

    def run() -> None:
        try:
            if trigger == "visit":
                services.record_field_visit(actor, shop.pk, location=SHOP_POSITION)
            else:
                services.record_activation(shop.pk)
        finally:
            connection.close()

    thread = threading.Thread(target=run)
    with transaction.atomic():
        anonymize_account(User.objects.get(pk=ambassador.user_id))
        thread.start()
        thread.join(timeout=1)
    thread.join(timeout=10)

    assert not thread.is_alive()
    assert not Commission.objects.exists()


# ------------------------------------------------------------- ordre des verrous (BE-064-a)
# Partout : compte, puis vitrine, puis inscription (scan du QR, suppression de compte).


def in_thread(operation, errors: list[BaseException]) -> threading.Thread:
    def run() -> None:
        try:
            operation()
        except BaseException as error:  # noqa: B036 - rapportée au test
            errors.append(error)
        finally:
            connection.close()

    return threading.Thread(target=run)


def start_after(monkeypatch, module, name: str, other: threading.Thread) -> None:
    """Lance `other` juste après `module.name` (verrou pris), et lui laisse une seconde pour
    prendre les siens ou attendre."""
    original = getattr(module, name)

    def paused(*args, **kwargs):
        result = original(*args, **kwargs)
        if not other.ident:
            other.start()
            other.join(timeout=1)
        return result

    monkeypatch.setattr(module, name, paused)


@pytest.mark.parametrize("visitor", ["ambassador", "staff"])
def test_the_ambassador_scanning_the_qr_during_a_visit_does_not_deadlock(monkeypatch, visitor):
    """Le scan tient le compte puis veut la vitrine ; la visite doit donc commencer par le
    compte, y compris celle de l'équipe, qui ouvre la commission de l'ambassadeur."""
    ambassador, shop = make_ambassador(), make_shop()
    refer(ambassador, shop)
    activate(shop)
    client = User.objects.get(pk=ambassador.user_id)
    actor = client if visitor == "ambassador" else make_admin()
    scanned = shop_services.get_qr_links(shop.owner, shop).qr_url
    errors: list[BaseException] = []
    visit = in_thread(
        lambda: services.record_field_visit(actor, shop.pk, location=SHOP_POSITION), errors
    )
    start_after(monkeypatch, trust_services, "_lock_live_account", visit)

    try:
        trust_services.confirm_by_qr(client, scanned)
    finally:
        visit.join(timeout=15)

    assert not visit.is_alive()
    assert errors == []
    assert FieldVisit.objects.count() == Transaction.objects.count() == 1


def test_a_visit_and_the_activation_event_do_not_deadlock(monkeypatch):
    """L'événement d'activation prend lui aussi le compte avant l'inscription."""
    ambassador, shop = make_ambassador(), make_shop()
    refer(ambassador, shop)
    activate(shop)
    actor = User.objects.get(pk=ambassador.user_id)
    errors: list[BaseException] = []
    event = in_thread(lambda: services.record_activation(shop.pk), errors)
    start_after(monkeypatch, shop_services, "visit_refusal", event)

    try:
        services.record_field_visit(actor, shop.pk, location=SHOP_POSITION)
    finally:
        event.join(timeout=15)

    assert not event.is_alive()
    assert errors == []
    assert Commission.objects.count() == 1


def test_simultaneous_attempts_never_exceed_the_refusal_quota():
    ambassador, shop = make_ambassador(), make_shop()
    refer(ambassador, shop)
    actor = User.objects.get(pk=ambassador.user_id)
    start = threading.Barrier(8)
    errors: list[BaseException] = []

    def far_visit() -> None:
        start.wait(timeout=10)
        services.record_field_visit(actor, shop.pk, location=(10.5, -12.0))

    threads = [in_thread(far_visit, errors) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    codes = sorted(getattr(error, "code", repr(error)) for error in errors)
    assert codes == ["rate_limited"] * 3 + ["visit_too_far"] * 5
    assert not FieldVisit.objects.exists()
