"""Adaptateur Orange Money (BE-046) : protocole supposé, à confirmer avec la documentation."""

import json

import pytest
import requests
import responses

from apps.payments import providers
from apps.payments.providers import (
    InitiationRequest,
    PaymentState,
    ProviderRejected,
    ProviderUncertain,
    WebhookSignatureError,
    WebhookUnreadableError,
)

from . import orange

REQUEST = InitiationRequest(
    merchant_reference="BTK-7",
    amount=1_000,
    currency="GNF",
    return_url="https://boutik224.test/r",
    cancel_url="https://boutik224.test/c",
    notification_url="https://boutik224.test/n",
    payer_phone="+224622000000",
)


@pytest.fixture
def adapter(settings):
    orange.configure(settings)
    return providers.get_provider("orange_money")


@pytest.fixture
def http():
    with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
        yield mock


@pytest.mark.parametrize("missing", list(orange.SETTINGS))
def test_an_incomplete_configuration_makes_the_operator_unavailable(settings, missing):
    orange.configure(settings)
    setattr(settings, missing, "")

    assert providers.get_provider("orange_money") is None


def test_operators_without_configuration_or_adapter_are_unavailable():
    assert providers.get_provider("orange_money") is None
    assert providers.get_provider("mtn_momo") is None
    assert providers.get_provider("inconnu") is None


def test_a_clear_text_base_url_is_refused_outside_debug(settings):
    orange.configure(settings)
    settings.ORANGE_MONEY_BASE_URL = "http://orange.example.test"

    assert providers.get_provider("orange_money") is None


def test_the_payer_phone_never_appears_in_a_representation():
    assert "622000000" not in repr(REQUEST)


def test_initiation_sends_server_values_and_returns_the_payment_page(adapter, http):
    orange.mock_initiation(http)

    result = adapter.initiate(REQUEST)

    assert (result.reference, result.payment_url) == ("PAYTOKEN1", orange.PAY_PAGE)
    token, payment = [call.request for call in http.calls]
    assert token.headers["Authorization"].startswith("Basic ")
    assert payment.headers["Authorization"] == "Bearer jeton-factice"
    assert json.loads(payment.body) == {
        "merchant_key": "merchant-key-factice",
        "currency": "GNF",
        "order_id": "BTK-7",
        "amount": 1_000,
        "return_url": "https://boutik224.test/r",
        "cancel_url": "https://boutik224.test/c",
        "notif_url": "https://boutik224.test/n",
        "lang": "fr",
        "reference": "Boutik224",
    }


@pytest.mark.parametrize("answer", [{"status": 401}, {"json": {}}, {"body": requests.Timeout()}])
def test_without_an_access_token_nothing_was_sent(adapter, http, answer):
    http.add(responses.POST, orange.TOKEN_URL, **answer)

    with pytest.raises(ProviderRejected):
        adapter.initiate(REQUEST)


@pytest.mark.parametrize(
    "answer",
    [{"status": 400}, {"status": 403}, {"body": requests.exceptions.ConnectTimeout()}],
)
def test_a_clear_refusal_is_definitive(adapter, http, answer):
    orange.mock_initiation(http, **answer)

    with pytest.raises(ProviderRejected):
        adapter.initiate(REQUEST)


@pytest.mark.parametrize(
    "answer",
    [
        {"body": requests.exceptions.ReadTimeout()},
        {"body": requests.ConnectionError()},
        {"status": 500},
        {"status": 302, "headers": {"Location": "https://ailleurs.example.test"}},
        {"status": 409},
        {"status": 201, "body": "<html>"},
        {"status": 201, "json": ["liste"]},
        {"status": 201, "json": {"pay_token": "P1"}},
        {"status": 201, "json": {"pay_token": "P 1", "payment_url": orange.PAY_PAGE}},
        {"status": 201, "json": {"pay_token": "P1", "payment_url": "javascript:alert(1)"}},
    ],
)
def test_an_uncertain_answer_is_reported_as_such(adapter, http, answer):
    orange.mock_initiation(http, **answer)

    with pytest.raises(ProviderUncertain) as caught:
        adapter.initiate(REQUEST)

    assert "factice" not in str(caught.value)
    assert caught.value.__cause__ is None


@pytest.mark.parametrize(
    ("status", "state"),
    [
        ("SUCCESS", PaymentState.PAID),
        ("FAILED", PaymentState.FAILED),
        ("EXPIRED", PaymentState.FAILED),
        ("PENDING", PaymentState.PENDING),
        ("INITIATED", PaymentState.PENDING),
        ("autre", PaymentState.UNKNOWN),
    ],
)
def test_status_query(adapter, http, status, state):
    orange.mock_token(http)
    http.add(
        responses.POST,
        orange.STATUS_URL,
        json={"status": status, "order_id": "BTK-7", "txnid": "T1"},
    )

    report = adapter.query_status(
        merchant_reference="BTK-7", amount=1_000, initiation_reference="P1"
    )

    assert (report.state, report.transaction_reference, report.amount) == (state, "T1", None)
    assert json.loads(http.calls[1].request.body) == {
        "order_id": "BTK-7",
        "amount": 1_000,
        "pay_token": "P1",
    }


@pytest.mark.parametrize(
    "answer",
    [
        {"status": 404},
        {"body": "?"},
        {"json": {}},
        {"json": {"status": "SUCCESS", "order_id": "X"}},
    ],
)
def test_an_unusable_status_answer_is_uncertain(adapter, http, answer):
    orange.mock_token(http)
    http.add(responses.POST, orange.STATUS_URL, **answer)

    with pytest.raises(ProviderUncertain):
        adapter.query_status(merchant_reference="BTK-7", amount=1_000, initiation_reference="P1")


def test_status_can_only_be_queried_with_the_payment_token(adapter):
    assert adapter.can_query("P1") is True
    assert adapter.can_query("") is False


def _read(adapter, body, signed=None):
    header = orange.signature(body) if signed is None else signed
    return adapter.read_webhook(body, {"X-Orange-Signature": header})


def test_a_signed_notification_is_read_without_any_phone_number(adapter):
    body = json.dumps(
        {
            "order_id": "BTK-7",
            "status": "SUCCESS",
            "txnid": "T1",
            "amount": "1000",
            "currency": "GNF",
            "msisdn": "+224622000000",
        }
    ).encode()

    report = _read(adapter, body)

    assert (report.merchant_reference, report.state) == ("BTK-7", PaymentState.PAID)
    assert (report.transaction_reference, report.amount, report.currency) == ("T1", 1_000, "GNF")
    assert "622000000" not in repr(report)


@pytest.mark.parametrize("signed", ["", "0" * 64, "é", orange.signature(b"{}")])
def test_a_wrong_signature_is_refused(adapter, signed):
    body = b'{"order_id": "BTK-7", "status": "SUCCESS"}'

    with pytest.raises(WebhookSignatureError):
        _read(adapter, body, signed)


@pytest.mark.parametrize(
    "body",
    [
        b"",
        b"<xml/>",
        b"[1]",
        b"\xff\xfe",
        b'{"status": "SUCCESS"}',
        b'{"order_id": 7, "status": "SUCCESS"}',
        b'{"order_id": "BTK-7"}',
        b"[" * 10_000,
    ],
)
def test_a_signed_but_unreadable_notification_is_refused(adapter, body):
    with pytest.raises(WebhookUnreadableError):
        _read(adapter, body)


@pytest.mark.parametrize("amount", [10.5, True, "1 000", None, [1]])
def test_an_amount_that_is_not_an_integer_is_not_guessed(adapter, amount):
    body = json.dumps({"order_id": "BTK-7", "status": "SUCCESS", "amount": amount}).encode()

    assert _read(adapter, body).amount is None


def test_the_sandbox_currency_is_translated(settings, http):
    orange.configure(settings)
    settings.ORANGE_MONEY_CURRENCY = "OUV"
    adapter = providers.get_provider("orange_money")
    orange.mock_initiation(http)

    adapter.initiate(REQUEST)
    body = b'{"order_id": "BTK-7", "status": "SUCCESS", "currency": "OUV"}'

    assert json.loads(http.calls[1].request.body)["currency"] == "OUV"
    assert _read(adapter, body).currency == "GNF"
