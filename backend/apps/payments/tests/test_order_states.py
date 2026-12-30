"""Machine d'états d'une commande : chaque transition autorisée ET interdite."""

from datetime import timedelta
from typing import cast

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone
from freezegun import freeze_time

from apps.payments.errors import InvalidOrderTransitionError
from apps.payments.models import PaymentOrder

from .factories import PaymentOrderFactory

pytestmark = pytest.mark.django_db

STATES = [
    "created",
    "pending",
    "paid",
    "failed",
    "expired",
    "service_activated",
    "completed",
    "refunded",
]
# expired -> paid et failed -> paid : confirmation tardive de l'opérateur (argent débité).
ALLOWED = {
    ("created", "pending"),
    ("created", "failed"),
    ("created", "expired"),
    ("pending", "paid"),
    ("pending", "failed"),
    ("pending", "expired"),
    ("expired", "paid"),
    ("failed", "paid"),
    ("paid", "service_activated"),
    ("paid", "refunded"),
    ("service_activated", "completed"),
    ("service_activated", "refunded"),
    ("completed", "refunded"),
}


def _order_in(state: str) -> PaymentOrder:
    order = cast(PaymentOrder, PaymentOrderFactory())
    paid = {}
    if state in ("paid", "service_activated", "completed", "refunded"):
        paid = {"paid_at": timezone.now(), "receipt_number": f"TEST-{order.pk}"}
    PaymentOrder.objects.filter(pk=order.pk).update(status=state, **paid)
    order.refresh_from_db()
    return order


@pytest.mark.parametrize(("source", "target"), sorted(ALLOWED))
def test_allowed_transition_is_saved(source, target):
    order = _order_in(source)

    order.transition_to(target)

    order.refresh_from_db()
    assert order.status == target


@pytest.mark.parametrize(
    ("source", "target"),
    [(s, t) for s in STATES for t in STATES if (s, t) not in ALLOWED],
)
def test_forbidden_transition_is_refused(source, target):
    order = _order_in(source)

    with pytest.raises(InvalidOrderTransitionError):
        order.transition_to(target)

    order.refresh_from_db()
    assert order.status == source


@pytest.mark.parametrize(("source", "target"), [("created", "pending"), ("pending", "paid")])
def test_a_stale_order_cannot_progress_even_if_beat_is_late(source, target):
    order = _order_in(source)

    with freeze_time(order.expires_at), pytest.raises(InvalidOrderTransitionError):
        order.transition_to(target)


@pytest.mark.parametrize("source", ["expired", "failed"])
def test_a_late_payment_is_flagged(source):
    order = _order_in(source)

    order.transition_to("paid")

    order.refresh_from_db()
    assert order.paid_late is True
    assert order.paid_at is not None


def test_a_payment_in_time_is_not_flagged():
    order = _order_in("pending")

    order.transition_to("paid")

    assert order.paid_late is False
    assert order.receipt_number.startswith(f"REC-{order.paid_at:%Y}-")


def test_receipt_numbers_are_unique():
    first, second = _order_in("pending"), _order_in("pending")

    first.transition_to("paid")
    second.transition_to("paid")

    assert first.receipt_number != second.receipt_number


def test_unpaid_order_has_no_receipt_number():
    assert PaymentOrderFactory().receipt_number is None


def test_idempotency_key_is_unique_per_buyer_in_database():
    order = PaymentOrderFactory()

    with pytest.raises(IntegrityError), transaction.atomic():
        PaymentOrderFactory(buyer=order.buyer, idempotency_key=order.idempotency_key)

    PaymentOrderFactory(idempotency_key=order.idempotency_key)  # autre compte : permis


@pytest.mark.parametrize("fields", [{"amount": 0}, {"duration_days": 0}, {"target_id": None}])
def test_database_refuses_incoherent_orders(fields):
    with pytest.raises(IntegrityError), transaction.atomic():
        PaymentOrderFactory(
            expires_at=timezone.now() + timedelta(minutes=15),
            **fields,
        )


@pytest.mark.parametrize(
    "fields",
    [
        {"status": "inconnu"},
        {"status": "paid"},
        {"status": "completed", "paid_at": timezone.now()},
        {"status": "refunded", "receipt_number": "REC-X"},
    ],
)
def test_database_refuses_an_incoherent_status(fields):
    order = PaymentOrderFactory()

    with pytest.raises(IntegrityError), transaction.atomic():
        PaymentOrder.objects.filter(pk=order.pk).update(**fields)
