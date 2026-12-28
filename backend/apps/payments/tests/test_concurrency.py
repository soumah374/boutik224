"""Verrous anti-concurrence (QA BE-045, M1) : ces tests échouent si l'un d'eux est retiré."""

import uuid

import pytest

from apps.core.models import OutboxEvent
from apps.payments import selectors, services
from apps.payments.models import PaymentOrder
from apps.referentials.tests.factories import CommuneFactory

from .factories import PaymentOrderFactory, TariffFactory
from .helpers import published_listing
from .threads import meeting, together

pytestmark = pytest.mark.django_db(transaction=True)


def test_two_creations_with_the_same_key_give_one_order(monkeypatch):
    TariffFactory()
    listing = published_listing()
    zone = CommuneFactory()
    key = uuid.uuid4()
    monkeypatch.setattr(selectors, "order_by_key", meeting(selectors.order_by_key))

    def create():
        _, created = services.create_order(
            listing.shop.owner,
            idempotency_key=key,
            product="listing_boost",
            listing_id=listing.pk,
            duration_days=7,
            commune=zone.code,
            operator="orange_money",
        )
        return created

    assert sorted(together(create, create), key=str) == [False, True]
    assert PaymentOrder.objects.count() == 1


def test_two_simultaneous_confirmations_publish_one_event(monkeypatch):
    order = PaymentOrderFactory()
    monkeypatch.setattr(services, "_paid_anomaly", meeting(services._paid_anomaly))

    def confirm():
        return services.mark_paid(order.pk, amount=order.amount, provider_reference="TX1").status

    assert together(confirm, confirm) == ["paid", "paid"]
    assert OutboxEvent.objects.filter(event_type="payment.order_paid").count() == 1
