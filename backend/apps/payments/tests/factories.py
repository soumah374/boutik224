"""Factories des paiements. Les tarifs sont des valeurs de test, jamais des tarifs réels."""

import uuid
from datetime import timedelta

import factory
from django.utils import timezone
from factory.django import DjangoModelFactory

from apps.accounts.tests.factories import ProUserFactory
from apps.payments.models import PaymentOrder, Tariff


class TariffFactory(DjangoModelFactory):
    class Meta:
        model = Tariff

    product = "listing_boost"
    duration_days = 7
    commune = None
    amount = 1_000
    effective_from = factory.LazyFunction(lambda: timezone.now() - timedelta(days=1))


class PaymentOrderFactory(DjangoModelFactory):
    """Commande « créée ». Les autres états s'obtiennent par les services."""

    class Meta:
        model = PaymentOrder

    buyer = factory.SubFactory(ProUserFactory, verified=True)
    product = "listing_boost"
    target_id = factory.Sequence(lambda n: n + 1)
    duration_days = 7
    amount = 1_000
    operator = "orange_money"
    idempotency_key = factory.LazyFunction(uuid.uuid4)
    expires_at = factory.LazyFunction(lambda: timezone.now() + timedelta(minutes=15))
