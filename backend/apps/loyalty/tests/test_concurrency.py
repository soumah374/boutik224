"""Un seul programme actif par vitrine et une seule carte, même sous concurrence (BE-040)."""

import threading
import time

import pytest
from django.db import IntegrityError, connection, transaction

from .helpers import STAMPS, make_client, make_program, make_shop, models, services


def _race(action, count: int = 5) -> list:
    barrier = threading.Barrier(count)
    results: list = []

    def run() -> None:
        try:
            barrier.wait()
            results.append(action())
        except Exception as exc:  # relevé par le test : un fil ne fait pas échouer pytest
            results.append(type(exc).__name__)
        finally:
            connection.close()

    threads = [threading.Thread(target=run) for _ in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)
    return results


@pytest.mark.django_db(transaction=True)
def test_simultaneous_creations_leave_a_single_active_program():
    shop = make_shop()

    def action() -> str:
        services().create_program(shop.owner, shop.pk, **STAMPS)
        return "created"

    results = _race(action)

    assert sorted(results) == ["ProgramExistsError"] * 4 + ["created"]
    assert models().Program.objects.count() == 1


@pytest.mark.django_db(transaction=True)
def test_simultaneous_openings_create_a_single_card():
    shop, client = make_shop(), make_client()
    make_program(shop)

    results = _race(lambda: services().open_card(shop.pk, client_id=client.pk).pk)

    assert len(set(results)) == 1 and len(results) == 5, results
    assert models().Card.objects.count() == 1


@pytest.mark.django_db
def test_database_refuses_a_second_active_program():
    shop = make_shop()
    make_program(shop)

    refused = pytest.raises(IntegrityError, match="loyalty_one_active_program")
    with refused, transaction.atomic():
        models().Program.objects.create(shop_id=shop.pk, kind="stamps")


@pytest.mark.django_db(transaction=True)
def test_opening_a_card_does_not_deadlock_with_the_owner_deletion(monkeypatch):
    """L'ouverture tient le programme puis, au commit, la vitrine (clé étrangère) : la suppression
    doit prendre ces deux verrous dans le même ordre."""
    from apps.accounts import services as account_services
    from apps.loyalty import selectors

    shop, client = make_shop(), make_client()
    make_program(shop)
    holds_program = threading.Event()
    latest_version = selectors.latest_version

    def slow_latest_version(program_id):
        holds_program.set()
        time.sleep(1.5)  # la suppression démarre et attend pendant ce temps
        return latest_version(program_id)

    monkeypatch.setattr(selectors, "latest_version", slow_latest_version)
    errors: list = []

    def opening() -> None:
        try:
            services().open_card(shop.pk, client_id=client.pk)
        except Exception as exc:
            errors.append(exc)
        finally:
            connection.close()

    thread = threading.Thread(target=opening)
    thread.start()
    assert holds_program.wait(timeout=10)
    try:
        account_services.anonymize_account(shop.owner)
    finally:
        thread.join(timeout=20)
    assert errors == []
    assert models().Card.objects.count() == 1
    assert not models().Program.objects.filter(status="active").exists()
