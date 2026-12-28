"""Concurrence : saisies simultanées et suppression de compte pendant un scan (BE-033)."""

import threading

import pytest
from celery.result import task_join_will_block
from django.db import connection, transaction

from apps.accounts import services as account_services
from apps.accounts.models import User
from apps.accounts.tests.factories import ModeratorFactory, UserFactory
from apps.core.models import OutboxEvent
from apps.trust import services, tasks

from .factories import ConfirmedTransactionFactory
from .helpers import make_client, make_shop, model, token_of
from .sms_helpers import PHONE, confirmed_by_sms, pending, wrong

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
        "SELECT count(*) FROM pg_stat_activity WHERE pg_backend_pid() = ANY(pg_blocking_pids(pid))"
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


@pytest.fixture
def no_eager_task(monkeypatch):
    """Celery en mode immédiat n'est pas sûr entre fils : son interdiction de `result.get()` est
    un drapeau global qui peut rester levé et faire échouer un test ultérieur."""
    monkeypatch.setattr(tasks.send_visit_code_sms, "apply_async", lambda **kwargs: None)
    yield
    assert not task_join_will_block()


def test_simultaneous_initiations_keep_one_pending_transaction(no_eager_task):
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


def while_held(first, second) -> list:
    """`first` s'exécute sans valider ; `second` démarre alors ; la validation n'a lieu que
    lorsque `second` attend ces verrous (ou a terminé). Aucun délai n'est supposé."""
    held, done = threading.Event(), threading.Event()

    def holder() -> str:
        with transaction.atomic():
            first()
            held.set()
            wait_until_blocking_someone(done)
        return "ok"

    def follower():
        assert held.wait(30)
        try:
            return second()
        finally:
            done.set()

    return in_threads(holder, follower)


def events_of(name: str) -> int:
    return OutboxEvent.objects.filter(event_type=f"transaction.{name}").count()


def test_two_decisions_cancel_only_once():
    subject = ConfirmedTransactionFactory()
    item = services.open_dispute(subject.client, subject.pk, "Je ne suis pas venu.")
    moderator = ModeratorFactory()

    def decide() -> str:
        services.decide_dispute(item.pk, accepted=True, moderator=moderator)
        return "decided"

    assert while_held(decide, decide) == ["ok", "InvalidDisputeTransitionError"]
    assert events_of("cancelled") == 1


def test_two_attachments_publish_once():
    confirmed_by_sms()
    client = UserFactory(phone=PHONE, verified=True)
    attach = lambda: services.attach_client(client)  # noqa: E731
    assert while_held(attach, attach) == ["ok", 0]
    assert events_of("client_linked") == 1


def test_attachment_waits_for_a_cancellation_in_progress():
    """Sinon les points seraient crédités après l'annulation."""
    _, subject = confirmed_by_sms()
    client = UserFactory(phone=PHONE, verified=True)

    def cancel() -> None:
        row = model().objects.select_for_update().get(pk=subject.pk)
        row.transition_to("cancelled")

    assert while_held(cancel, lambda: services.attach_client(client)) == ["ok", 1]
    assert events_of("client_linked") == 0


def test_code_entered_again_while_the_client_logs_in_does_not_deadlock():
    shop, created, code = pending()
    services.confirm_by_code(shop.owner, shop.pk, created.pk, code)
    client = UserFactory(phone=PHONE, verified=True)

    def confirm_again() -> None:
        services.confirm_by_code(shop.owner, shop.pk, created.pk, code)

    results = while_held(lambda: services.attach_client(client), confirm_again)
    assert results == ["ok", "InvalidTransactionTransitionError"]


def test_entering_the_number_waits_for_the_code_being_confirmed(monkeypatch):
    shop, created, code = pending()
    monkeypatch.setattr(tasks.send_visit_code_sms, "apply_async", lambda **kwargs: None)
    results = while_held(
        lambda: services.confirm_by_code(shop.owner, shop.pk, created.pk, code),
        lambda: services.initiate_by_sms(shop.owner, shop.pk, PHONE).pk,
    )
    assert results[0] == "ok"
    assert results[1] != created.pk
    row = model().objects.get(pk=created.pk)
    assert (row.status, row.code_hash) == ("confirmed", "")


def test_confirmation_waits_for_an_account_deletion_from_its_start():
    client = UserFactory(phone=PHONE, verified=True)
    shop, created, code = pending()
    locked, done = threading.Event(), threading.Event()

    def delete() -> str:
        with transaction.atomic():
            User.objects.select_for_update().get(pk=client.pk)
            locked.set()
            wait_until_blocking_someone(done)
            account_services.anonymize_account(User.objects.get(pk=client.pk))
        return "deleted"

    def confirm() -> None:
        assert locked.wait(30)
        try:
            services.confirm_by_code(shop.owner, shop.pk, created.pk, code)
        finally:
            done.set()

    assert in_threads(delete, confirm) == ["deleted", "TransactionExpiredError"]
    assert model().objects.get().client_id is None
