"""Concurrence : saisies simultanées et suppression de compte pendant un scan (BE-033)."""

import threading

import pytest
from django.db import connection, transaction

from apps.accounts import services as account_services
from apps.accounts.tests.factories import UserFactory
from apps.trust import services

from .helpers import make_client, make_shop, model, token_of
from .sms_helpers import PHONE, pending, wrong

pytestmark = pytest.mark.django_db(transaction=True)


def in_threads(*targets) -> list:
    results: list = [None] * len(targets)

    def run(index, target) -> None:
        try:
            results[index] = target()
        except Exception as exc:
            results[index] = type(exc).__name__
        finally:
            connection.close()

    threads = [threading.Thread(target=run, args=item) for item in enumerate(targets)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    return results


def wait_until_blocking_someone(done: threading.Event) -> None:
    """Rend la main quand un autre processus attend nos verrous (ou a déjà terminé)."""
    query = (
        "SELECT count(*) FROM pg_stat_activity "
        "WHERE pg_backend_pid() = ANY(pg_blocking_pids(pid))"
    )
    for _ in range(600):
        if done.wait(0.05):
            return
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_stat_clear_snapshot()")
            cursor.execute(query)
            if cursor.fetchone()[0]:
                return


def test_scan_waits_for_an_account_deletion_in_progress():
    """Échoue si `select_for_update` disparaît de `_lock_live_account` (rapport QA BE-032)."""
    shop, client = make_shop(), make_client()
    token = token_of(shop)
    deleted, done = threading.Event(), threading.Event()

    def delete() -> None:
        with transaction.atomic():
            account_services.anonymize_account(type(client).objects.get(pk=client.pk))
            deleted.set()
            wait_until_blocking_someone(done)

    def scan() -> str:
        assert deleted.wait(30)
        try:
            services.confirm_by_qr(client, token)
            return "created"
        finally:
            done.set()

    assert in_threads(delete, scan)[1] == "AccountUnavailableError"
    assert not model().objects.exists()


def test_simultaneous_initiations_keep_one_pending_transaction():
    shop = make_shop()
    barrier = threading.Barrier(3)

    def run() -> int:
        barrier.wait()
        return services.initiate_by_sms(shop.owner, shop.pk, PHONE).pk

    results = in_threads(run, run, run)
    assert len(set(results)) == 1, results
    assert model().objects.count() == 1


def test_simultaneous_wrong_codes_cannot_exceed_three_attempts():
    shop, created, code = pending()
    barrier = threading.Barrier(6)

    def run() -> None:
        barrier.wait()
        services.confirm_by_code(shop.owner, shop.pk, created.pk, wrong(code))

    assert in_threads(*[run] * 6) == ["InvalidCodeError"] * 6
    assert model().objects.get().code_attempts == 3


def test_simultaneous_confirmations_confirm_once():
    shop, created, code = pending()
    barrier = threading.Barrier(4)

    def run() -> str:
        barrier.wait()
        services.confirm_by_code(shop.owner, shop.pk, created.pk, code)
        return "confirmed"

    results = in_threads(*[run] * 4)
    assert sorted(results) == ["InvalidTransactionTransitionError"] * 3 + ["confirmed"]


def test_confirmation_racing_an_account_deletion_never_links_the_deleted_account():
    client = UserFactory(phone=PHONE, verified=True)
    shop, created, code = pending()
    barrier = threading.Barrier(2)

    def delete() -> None:
        barrier.wait()
        account_services.anonymize_account(type(client).objects.get(pk=client.pk))

    def confirm() -> None:
        barrier.wait()
        services.confirm_by_code(shop.owner, shop.pk, created.pk, code)

    in_threads(delete, confirm)
    subject = model().objects.get()
    assert subject.client_phone_hash == "" or subject.client_id is None
    assert subject.status in {"expired", "confirmed"}
