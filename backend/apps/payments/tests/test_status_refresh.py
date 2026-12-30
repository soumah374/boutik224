"""Interrogation du statut chez l'opérateur, service repris par BE-049."""

from datetime import timedelta

import pytest
import responses
from django.utils import timezone

from apps.payments import services
from apps.payments.errors import (
    OperatorUnavailableError,
    OrderNotFoundError,
    PaymentAmountMismatchError,
    PaymentUnconfirmedError,
    UnusableConfirmationError,
)
from apps.payments.models import PaymentAnomaly

from . import orange
from .factories import PaymentOrderFactory

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _configured(settings):
    orange.configure(settings)


@pytest.fixture
def http():
    with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
        yield mock


@pytest.fixture
def order():
    order = PaymentOrderFactory()
    services.mark_pending(order.pk, initiation_reference="P1")
    return order


def test_a_successful_payment_is_recorded_once(order, http):
    orange.mock_status(http, order)

    assert services.refresh_order_status(order.pk).status == "paid"
    calls = len(http.calls)
    assert services.refresh_order_status(order.pk).status == "paid"
    assert len(http.calls) == calls


@pytest.mark.parametrize(
    ("answer", "status"),
    [("FAILED", "failed"), ("EXPIRED", "failed"), ("PENDING", "pending"), ("?", "pending")],
)
def test_other_answers(order, http, answer, status):
    orange.mock_status(http, order, status=answer)

    assert services.refresh_order_status(order.pk).status == status


def test_an_expired_order_paid_late_is_recovered(order, http):
    type(order).objects.filter(pk=order.pk).update(expires_at=timezone.now() - timedelta(1))
    orange.mock_status(http, order)

    assert services.refresh_order_status(order.pk).paid_late is True


@pytest.mark.parametrize(
    ("changes", "error"),
    [({"amount": 5}, PaymentAmountMismatchError), ({"txnid": ""}, UnusableConfirmationError)],
)
def test_an_incoherent_answer_is_recorded(order, http, changes, error):
    orange.mock_status(http, order, **changes)

    with pytest.raises(error):
        services.refresh_order_status(order.pk)

    assert PaymentAnomaly.objects.count() == 1


def test_an_unreachable_operator(order, http):
    orange.mock_token(http)
    http.add(responses.POST, orange.STATUS_URL, status=500)

    with pytest.raises(PaymentUnconfirmedError):
        services.refresh_order_status(order.pk)


def test_nothing_to_ask_without_a_payment_token(http):
    order = PaymentOrderFactory()
    services.mark_pending(order.pk)

    assert services.refresh_order_status(order.pk).status == "pending"
    assert not http.calls


def test_unknown_order_and_unconfigured_operator(order, settings):
    with pytest.raises(OrderNotFoundError):
        services.refresh_order_status(999_999)
    settings.ORANGE_MONEY_CLIENT_ID = ""
    with pytest.raises(OperatorUnavailableError):
        services.refresh_order_status(order.pk)
