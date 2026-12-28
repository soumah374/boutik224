"""Factories des transactions (BE-032).

`ConfirmedTransactionFactory` passe par `Transaction.transition_to` (machine d'états), jamais par
un `status=` forcé.
"""

import factory
from factory.django import DjangoModelFactory

from apps.accounts.tests.factories import UserFactory
from apps.shops.tests.factories import ActiveShopFactory
from apps.trust.models import Transaction
from apps.trust.services import conakry_day


class TransactionFactory(DjangoModelFactory):
    class Meta:
        model = Transaction

    shop = factory.SubFactory(ActiveShopFactory)
    client = factory.SubFactory(UserFactory, verified=True)
    method = Transaction.Method.QR
    day = factory.LazyFunction(conakry_day)


class ConfirmedTransactionFactory(TransactionFactory):
    @classmethod
    def _create(cls, model_class, *args, **kwargs):
        created = super()._create(model_class, *args, **kwargs)
        created.transition_to(Transaction.Status.CONFIRMED)
        return created
