"""POST /api/v1/payments/orders/{id}/pay/ : lancement chez l'opérateur (BE-046)."""

import json
import logging
from datetime import timedelta

import pytest
import requests
import responses
from django.db import connection
from django.utils import timezone

from apps.accounts.tests.factories import ProUserFactory
from apps.payments import services

from . import orange
from .factories import PaymentOrderFactory
from .helpers import ORDERS_URL
from .threads import together

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _configured(settings):
    orange.configure(settings)


@pytest.fixture
def http():
    with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
        yield mock


@pytest.fixture
def order(api_client):
    order = PaymentOrderFactory()
    api_client.force_authenticate(order.buyer)
    return order


def _pay(client, order, **kwargs):
    return client.post(f"{ORDERS_URL}{order.pk}/pay/", **kwargs)


def _payments(http):
    return [c.request for c in http.calls if c.request.url == orange.PAYMENT_URL]


def test_payment_starts_with_server_values_only(api_client, order, http):
    orange.mock_initiation(http)

    response = _pay(
        api_client,
        order,
        data={"amount": 1, "return_url": "https://pirate.example"},
        format="json",
        HTTP_HOST="localhost",
    )

    assert response.status_code == 200, response.json()
    assert response.json()["payment_url"] == orange.PAY_PAGE
    assert response.json()["status"] == "pending"
    sent = json.loads(_payments(http)[0].body)
    assert (sent["amount"], sent["order_id"]) == (order.amount, f"BTK-{order.pk}")
    assert sent["return_url"] == f"https://boutik224.test/paiements/retour?order={order.pk}"
    assert sent["cancel_url"] == f"{sent['return_url']}&cancelled=1"
    assert sent["notif_url"] == f"https://boutik224.test{orange.WEBHOOK_PATH}"
    order.refresh_from_db()
    assert (order.initiation_reference, order.provider_reference) == ("PAYTOKEN1", "")


def test_asking_again_returns_the_same_page_without_calling_the_operator(api_client, order, http):
    orange.mock_initiation(http)

    first, second = _pay(api_client, order), _pay(api_client, order)

    assert (second.status_code, second.json()["payment_url"]) == (200, first.json()["payment_url"])
    assert len(_payments(http)) == 1


@pytest.mark.parametrize("operator", ["orange_money", "mtn_momo"])
def test_an_unconfigured_operator_leaves_the_order_untouched(
    api_client, order, settings, operator
):
    settings.ORANGE_MONEY_MERCHANT_KEY = ""
    type(order).objects.filter(pk=order.pk).update(operator=operator)

    response = _pay(api_client, order)

    assert (response.status_code, response.json()["code"]) == (503, "operator_unavailable")
    order.refresh_from_db()
    assert order.status == "created"


def test_a_refusal_fails_the_order(api_client, order, http):
    orange.mock_initiation(http, status=400)

    response = _pay(api_client, order)

    assert (response.status_code, response.json()["code"]) == (502, "payment_initiation_failed")
    order.refresh_from_db()
    assert order.status == "failed"
    assert _pay(api_client, order).json()["code"] == "order_not_payable"


@pytest.mark.parametrize(
    "answer",
    [{"body": requests.exceptions.ReadTimeout()}, {"status": 201, "body": "<html>"}],
)
def test_an_unknown_result_stays_queryable_and_is_never_sent_twice(
    api_client, order, http, answer, caplog
):
    orange.mock_initiation(http, **answer)

    with caplog.at_level(logging.INFO):
        first, second = _pay(api_client, order), _pay(api_client, order)

    for response in (first, second):
        assert (response.status_code, response.json()["code"]) == (
            502,
            "payment_initiation_unknown",
        )
    order.refresh_from_db()
    assert (order.status, order.payment_url) == ("pending", "")
    assert len(_payments(http)) == 1
    assert "factice" not in caplog.text + first.content.decode()


def test_only_the_buyer_can_pay(api_client, order, http):
    api_client.force_authenticate(ProUserFactory())
    assert _pay(api_client, order).status_code == 404

    api_client.force_authenticate(None)
    assert _pay(api_client, order).status_code == 401
    assert not http.calls


def test_an_expired_order_is_not_sent(api_client, order, http):
    type(order).objects.filter(pk=order.pk).update(expires_at=timezone.now() - timedelta(1))

    response = _pay(api_client, order)

    assert (response.status_code, response.json()["code"]) == (409, "order_expired")
    order.refresh_from_db()
    assert order.status == "expired"
    assert not http.calls


def test_a_paid_order_is_not_sent_again(api_client, order, http):
    services.mark_paid(order.pk, amount=order.amount, provider_reference="T1")

    response = _pay(api_client, order)

    assert (response.status_code, response.json()["code"]) == (409, "order_not_payable")
    assert not http.calls


@pytest.mark.django_db(transaction=True)
def test_two_simultaneous_requests_send_one_payment_outside_any_transaction(order, http):
    in_transaction = []

    def answer(request):
        in_transaction.append(connection.in_atomic_block)
        body = {"pay_token": "P1", "payment_url": orange.PAY_PAGE}
        return 201, {}, json.dumps(body)

    orange.mock_token(http)
    http.add_callback(responses.POST, orange.PAYMENT_URL, callback=answer)

    def pay():
        return services.pay_order(order.buyer_id, order.pk).payment_url

    together(pay, pay)

    assert in_transaction == [False]
