"""Un seul programme actif par vitrine et une seule carte, même sous concurrence (BE-040)."""

import threading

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
