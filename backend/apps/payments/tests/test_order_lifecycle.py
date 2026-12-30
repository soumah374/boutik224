"""Services des adaptateurs (BE-046), expiration après 15 minutes, confirmations tardives."""

import logging
from datetime import timedelta

import pytest
from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone
from freezegun import freeze_time

from apps.core.models import OutboxEvent
from apps.payments import services, tasks
from apps.payments.errors import (
    InvalidOrderTransitionError,
    OrderExpiredError,
    OrderNotFoundError,
    PaymentAmountMismatchError,
    PaymentReferenceConflictError,
    UnusableConfirmationError,
)
from apps.payments.models import PaymentAnomaly, PaymentOrder

from .factories import PaymentOrderFactory

pytestmark = pytest.mark.django_db


def _pay(order, amount=None, reference=None):
    return services.mark_paid(
        order.pk,
        amount=order.amount if amount is None else amount,
        provider_reference=reference or f"TX{order.pk}",
    )


def _paid_events():
    return list(OutboxEvent.objects.filter(event_type="payment.order_paid"))


def _status(order):
    order.refresh_from_db()
    return order.status


def _after_deadline(order):
    return freeze_time(order.expires_at + timedelta(seconds=1))


def test_pending_then_paid_publishes_the_event_once():
    order = PaymentOrderFactory()

    services.mark_pending(order.pk, initiation_reference="INIT1")
    services.mark_pending(order.pk, initiation_reference="INIT1")
    _pay(order)
    _pay(order)  # webhook rejoué

    assert _status(order) == "paid"
    assert [e.payload for e in _paid_events()] == [{"version": 1, "order_id": order.pk}]
    assert not PaymentAnomaly.objects.exists()


def test_a_confirmation_that_precedes_the_initiation_answer_is_accepted():
    order = PaymentOrderFactory()

    _pay(order)
    services.mark_pending(order.pk, initiation_reference="INIT1")

    assert _status(order) == "paid"
    assert order.provider_reference == f"TX{order.pk}"
    assert order.initiation_fingerprint  # la référence secrète n'est pas gardée
    assert order.initiation_reference == ""


@pytest.mark.parametrize("amount", [999, 1_001])
def test_a_wrong_amount_is_refused_and_recorded(amount, caplog):
    order = PaymentOrderFactory()
    services.mark_pending(order.pk)

    for _ in range(2):
        with caplog.at_level(logging.ERROR), pytest.raises(PaymentAmountMismatchError):
            _pay(order, amount=amount)

    assert _status(order) == "pending"
    assert not _paid_events()
    anomaly = PaymentAnomaly.objects.get()
    assert (anomaly.order_id, anomaly.kind, anomaly.amount) == (order.pk, "amount_mismatch", amount)
    assert "payment_anomaly" in caplog.text


def test_a_second_debit_on_a_paid_order_is_recorded():
    order = PaymentOrderFactory()
    _pay(order)

    with pytest.raises(PaymentReferenceConflictError):
        _pay(order, reference="AUTRE")

    anomaly = PaymentAnomaly.objects.get()
    assert (anomaly.kind, anomaly.provider_reference) == ("second_payment", "AUTRE")
    assert len(_paid_events()) == 1


def test_a_reference_cannot_pay_two_orders():
    first, second = PaymentOrderFactory(), PaymentOrderFactory()
    _pay(first, reference="SAME")

    with pytest.raises(PaymentReferenceConflictError):
        _pay(second, reference="SAME")

    assert _status(second) == "created"
    assert PaymentAnomaly.objects.get().kind == "reference_reused"


@pytest.mark.parametrize("reference", ["", "avec espace", "x" * 101])
def test_an_unusable_provider_reference_is_refused(reference):
    order = PaymentOrderFactory()

    with pytest.raises(UnusableConfirmationError):
        services.mark_paid(order.pk, amount=order.amount, provider_reference=reference)


def test_failed_is_idempotent_and_refused_after_payment():
    order, paid = PaymentOrderFactory(), PaymentOrderFactory()
    _pay(paid)

    services.mark_failed(order.pk)
    services.mark_failed(order.pk)

    assert _status(order) == "failed"
    with pytest.raises(InvalidOrderTransitionError):
        services.mark_failed(paid.pk)
    with pytest.raises(InvalidOrderTransitionError):
        services.mark_pending(order.pk)


def test_unknown_order():
    with pytest.raises(OrderNotFoundError):
        services.mark_failed(999_999)


def test_a_stale_order_cannot_be_initiated_and_is_expired():
    order = PaymentOrderFactory()

    with _after_deadline(order), pytest.raises(OrderExpiredError):
        services.mark_pending(order.pk)

    assert _status(order) == "expired"


def test_a_stale_order_reported_failed_is_simply_expired():
    order = PaymentOrderFactory()

    with _after_deadline(order):
        services.mark_failed(order.pk)

    assert _status(order) == "expired"


@pytest.mark.parametrize("before", ["created", "pending", "expired", "failed"])
def test_money_confirmed_after_the_deadline_is_never_lost(before):
    order = PaymentOrderFactory()
    if before == "pending":
        services.mark_pending(order.pk)
    if before == "failed":
        services.mark_failed(order.pk)

    with _after_deadline(order):
        if before == "expired":
            services.expire_due_orders()
        _pay(order)

    assert _status(order) == "paid"
    assert order.paid_late is True
    assert order.receipt_number
    assert len(_paid_events()) == 1


def test_expiry_task_expires_only_due_open_orders_and_is_replayable():
    now = timezone.now()
    due = PaymentOrderFactory.create_batch(3, expires_at=now - timedelta(seconds=1))
    fresh = PaymentOrderFactory()
    paid = PaymentOrderFactory()
    _pay(paid)
    PaymentOrder.objects.filter(pk=paid.pk).update(expires_at=now - timedelta(days=1))

    assert services.expire_due_orders(batch_size=2) == 3
    assert services.expire_due_orders() == 0
    tasks.expire_payment_orders()

    assert {_status(o) for o in due} == {"expired"}
    assert (_status(fresh), _status(paid)) == ("created", "paid")


def test_order_expires_after_fifteen_minutes():
    with freeze_time("2026-12-28 10:00:00"):
        order = PaymentOrderFactory()
    with freeze_time("2026-12-28 10:14:59"):
        assert services.expire_due_orders() == 0
    with freeze_time("2026-12-28 10:15:00"):
        assert services.expire_due_orders() == 1
    assert _status(order) == "expired"


def test_beat_schedules_the_expiry():
    entry = settings.CELERY_BEAT_SCHEDULE["payments-expire-orders"]

    assert entry == {"task": "apps.payments.tasks.expire_payment_orders", "schedule": 60.0}


@pytest.mark.django_db(transaction=True)
def test_expiry_skips_an_order_locked_by_another_writer():
    order = PaymentOrderFactory(expires_at=timezone.now() - timedelta(seconds=1))
    other = connection.copy()
    try:
        other.set_autocommit(False)
        with other.cursor() as cursor:
            cursor.execute(
                "SELECT id FROM payments_paymentorder WHERE id = %s FOR UPDATE", [order.pk]
            )
        with transaction.atomic():
            with connection.cursor() as cursor:  # sans `skip_locked` : échouer, pas se figer
                cursor.execute("SET LOCAL lock_timeout = '2s'")
            assert services.expire_due_orders() == 0
        other.rollback()
    finally:
        other.close()
    assert services.expire_due_orders() == 1


def test_an_initiation_reference_of_another_order_is_refused():
    first, second = PaymentOrderFactory(), PaymentOrderFactory()
    services.mark_pending(first.pk, initiation_reference="INIT1")

    with pytest.raises(PaymentReferenceConflictError):
        services.mark_pending(second.pk, initiation_reference="INIT1")

    assert _status(second) == "created"
