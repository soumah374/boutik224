"""Références d'initiation et de transaction (QA BE-045, M2), confirmations inexploitables (m2)."""

import logging

import pytest

from apps.payments import services
from apps.payments.errors import PaymentReferenceConflictError, UnusableConfirmationError
from apps.payments.models import PaymentAnomaly

from .factories import PaymentOrderFactory

pytestmark = pytest.mark.django_db


def _paid(order, reference="TXN1"):
    return services.mark_paid(order.pk, amount=order.amount, provider_reference=reference)


def test_an_initiation_reference_arriving_after_pending_is_recorded():
    order = PaymentOrderFactory()
    services.mark_pending(order.pk)

    services.mark_pending(order.pk, initiation_reference="INIT1", payment_url="https://p.example/1")

    order.refresh_from_db()
    assert (order.status, order.initiation_reference) == ("pending", "INIT1")
    assert order.payment_url == "https://p.example/1"


def test_the_two_references_are_kept_apart():
    order = PaymentOrderFactory()
    services.mark_pending(order.pk, initiation_reference="INIT1")

    _paid(order)
    _paid(order, "INIT1")  # même débit, désigné par sa référence d'initiation

    order.refresh_from_db()
    assert order.provider_reference == "TXN1"
    assert order.initiation_reference == ""  # secret effacé, son empreinte suffit
    assert not PaymentAnomaly.objects.exists()


def test_a_second_initiation_reference_is_refused():
    order = PaymentOrderFactory()
    services.mark_pending(order.pk, initiation_reference="INIT1")

    with pytest.raises(PaymentReferenceConflictError):
        services.mark_pending(order.pk, initiation_reference="INIT2")


@pytest.mark.parametrize(
    ("amount", "reference"),
    [(1_000, "MP1234/A"), (2**63, "TXN1"), (-1, "TXN1"), (1_000, "x" * 101)],
)
def test_an_unusable_confirmation_leaves_a_trace(amount, reference, caplog):
    order = PaymentOrderFactory()

    for _ in range(2):
        with caplog.at_level(logging.ERROR), pytest.raises(UnusableConfirmationError):
            services.mark_paid(order.pk, amount=amount, provider_reference=reference)

    order.refresh_from_db()
    assert order.status == "created"
    anomaly = PaymentAnomaly.objects.get()
    assert (anomaly.kind, anomaly.provider_reference) == ("unusable_confirmation", "")
    assert anomaly.amount == (amount if 0 <= amount < 2**63 else 0)
    assert "payment_anomaly" in caplog.text
    assert reference not in caplog.text
