"""L'interface convient à un opérateur comme MTN MoMo (BE-047), sans l'implémenter : référence
choisie par nous avant l'appel, aucun jeton de notification."""

import uuid

import pytest

from apps.payments import providers, services
from apps.payments.errors import (
    PaymentInitiationUnknownError,
    PaymentReferenceConflictError,
    PaymentUnconfirmedError,
)
from apps.payments.models import PaymentAnomaly
from apps.payments.providers import PaymentReport, PaymentState

from .factories import PaymentOrderFactory

pytestmark = pytest.mark.django_db


class PushProvider:
    """Faux opérateur : la demande est poussée sur le téléphone, le rappel n'est pas authentifié."""

    operator = "mtn_momo"
    allowed_networks: tuple[str, ...] = ()
    uses_notification_token = False
    needs_payer_phone = False
    answer = PaymentState.PENDING
    sent: list[str] = []

    @staticmethod
    def is_configured():
        return True

    def new_initiation_reference(self):
        return str(uuid.uuid4())

    def initiate(self, request):
        self.sent.append(request.reference)
        raise providers.ProviderUncertain("timeout")

    def query_status(self, *, merchant_reference, amount, initiation_reference):
        assert initiation_reference == self.sent[-1]
        return PaymentReport(self.answer, transaction_reference="363440463")

    def read_webhook(self, body, headers):
        return PaymentReport(PaymentState.PAID, transaction_reference="FORGEE")


@pytest.fixture
def momo(monkeypatch):
    monkeypatch.setitem(providers._PROVIDERS, "mtn_momo", PushProvider)
    PushProvider.sent = []
    PushProvider.answer = PaymentState.PENDING
    return PushProvider


@pytest.fixture
def order(momo):
    order = PaymentOrderFactory(operator="mtn_momo")
    with pytest.raises(PaymentInitiationUnknownError):
        services.pay_order(order.buyer_id, order.pk)
    order.refresh_from_db()
    return order


def _notify(order):
    services.handle_webhook("mtn_momo", PushProvider.sent[-1], b"{}", {}, "127.0.0.1")


def test_our_reference_is_stored_before_the_call_so_an_unknown_result_stays_queryable(momo, order):
    assert (order.status, order.initiation_reference) == ("pending", momo.sent[0])
    momo.answer = PaymentState.PAID

    assert services.refresh_order_status(order.pk).status == "paid"


def test_a_callback_only_triggers_the_query(momo, order):
    with pytest.raises(PaymentUnconfirmedError):
        _notify(order)
    momo.answer = PaymentState.PAID
    _notify(order)
    with pytest.raises(PaymentReferenceConflictError):  # autre transaction : gardée, rien de payé
        _notify(order)

    order.refresh_from_db()
    assert (order.status, order.provider_reference) == ("paid", "363440463")
    assert PaymentAnomaly.objects.get().kind == "second_payment"
