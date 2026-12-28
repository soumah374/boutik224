"""Une transaction par jour, client et boutique, même sous concurrence (BE-032)."""

import threading

import pytest
from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from .helpers import make_client, make_shop, model, token_of


@pytest.mark.django_db(transaction=True)
def test_simultaneous_scans_create_a_single_transaction():
    from apps.trust import services
    from apps.trust.errors import DailyTransactionExistsError

    shop, client = make_shop(), make_client()
    token = token_of(shop)
    barrier = threading.Barrier(5)
    results: list[str] = []

    def run() -> None:
        try:
            barrier.wait()
            services.confirm_by_qr(client, token)
            results.append("created")
        except DailyTransactionExistsError:
            results.append("refused")
        finally:
            connection.close()

    threads = [threading.Thread(target=run) for _ in range(5)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)
    assert sorted(results) == ["created"] + ["refused"] * 4
    assert model().objects.count() == 1


@pytest.mark.django_db
def test_database_refuses_a_second_row_for_the_same_day():
    shop, client = make_shop(), make_client()
    row = {"shop_id": shop.pk, "client": client, "method": "qr", "day": timezone.now().date()}
    model().objects.create(**row)
    refused = pytest.raises(IntegrityError, match="trust_one_per_client_shop_day")
    with refused, transaction.atomic():
        model().objects.create(**{**row, "method": "sms"})


@pytest.mark.django_db
def test_unrelated_integrity_error_is_not_reported_as_a_duplicate(monkeypatch):
    from apps.trust import services

    def broken(**kwargs):
        raise IntegrityError("autre contrainte")

    monkeypatch.setattr(services.Transaction.objects, "create", broken)
    with pytest.raises(IntegrityError, match="autre contrainte"):
        services.confirm_by_qr(make_client(), token_of(make_shop()))
