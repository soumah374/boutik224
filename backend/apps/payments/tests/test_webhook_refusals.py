"""Limite des fausses notifications (BE-049, préalable à la production relevé en BE-046)."""

import logging

import pytest
import redis
from django.contrib.admin import site
from freezegun import freeze_time

from apps.payments import services
from apps.payments.models import PaymentAnomaly

from . import momo, orange
from .factories import PaymentOrderFactory

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _configured(settings):
    orange.configure(settings)
    settings.PAYMENT_WEBHOOK_REFUSAL_LIMIT = 3


@pytest.fixture
def order():
    order = PaymentOrderFactory()
    services.mark_pending(
        order.pk, initiation_reference="P1", notification_token=orange.NOTIF_TOKEN
    )
    return order


def forged(client, order, **meta):
    body = orange.notification(token="jeton-invente-0123456789")
    return orange.deliver(client, order, body, **meta).status_code


def test_repeated_false_notifications_are_cut_without_query_nor_log(
    api_client, order, caplog, django_assert_num_queries
):
    assert [forged(api_client, order) for _ in range(3)] == [401, 401, 401]
    assert {r.levelno for r in caplog.records if "webhook_refused" in r.message} == {
        logging.WARNING
    }
    caplog.clear()
    with django_assert_num_queries(0):
        assert forged(api_client, order) == 429
    assert "payment_webhook_refused" not in caplog.text


def test_another_address_is_not_affected(api_client, order):
    for _ in range(4):
        forged(api_client, order, REMOTE_ADDR="203.0.113.9")
    assert forged(api_client, order, REMOTE_ADDR="198.51.100.7") == 401


def test_an_unconfirmed_but_authentic_notification_does_not_count(api_client, order, monkeypatch):
    def unavailable(order_id):
        raise services.PaymentUnconfirmedError()

    monkeypatch.setattr(services, "refresh_order_status", unavailable)
    answers = [orange.deliver(api_client, order).status_code for _ in range(5)]
    assert answers == [503] * 5


def test_without_redis_notifications_are_still_read(api_client, order, monkeypatch):
    def broken(*args, **kwargs):
        raise redis.ConnectionError("panne")

    monkeypatch.setattr(services, "hit", broken)
    monkeypatch.setattr(services, "get_redis", broken)
    assert [forged(api_client, order) for _ in range(5)] == [401] * 5


def test_the_anomalies_of_one_order_are_bounded(order):
    for amount in range(1, 40):
        services.record_anomaly(order, "amount_mismatch", "", amount)
    assert PaymentAnomaly.objects.count() == services.MAX_ANOMALIES_PER_ORDER


def test_authentic_notifications_never_use_up_the_limit(api_client, order):
    wrong = orange.notification(amount=5)
    assert [orange.deliver(api_client, order, wrong).status_code for _ in range(5)] == [400] * 5
    assert forged(api_client, order) == 401


def test_the_limit_is_kept_per_operator(api_client, order, settings):
    momo.configure(settings)
    for _ in range(4):
        momo.deliver(api_client, "reference-inventee", b'{"status": "SUCCESSFUL"}')
    assert forged(api_client, order) == 401


def test_the_limit_ends_with_its_window(api_client, order):
    with freeze_time("2027-01-04 10:00:00") as clock:
        for _ in range(10):
            forged(api_client, order)
        clock.tick(61)
        assert forged(api_client, order) == 401


def test_false_amounts_do_not_hide_a_second_payment(order):
    for amount in range(1, 40):
        services.record_anomaly(order, "amount_mismatch", "", amount)
    services.record_anomaly(order, "second_payment", "T2", 1000)
    assert PaymentAnomaly.objects.filter(kind="second_payment").count() == 1


def test_anomalies_are_read_only_in_the_admin(order):
    services.record_anomaly(order, "second_payment", "T2", 1000)
    model_admin = site.get_model_admin(PaymentAnomaly)
    assert not model_admin.has_add_permission(None)
    assert not model_admin.has_change_permission(None)
    assert not model_admin.has_delete_permission(None)
