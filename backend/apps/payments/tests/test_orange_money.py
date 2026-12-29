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
    WebhookUnreadableError,
)
from apps.payments.providers.base import post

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
    assert result.notification_token == orange.NOTIF_TOKEN
    assert orange.NOTIF_TOKEN not in repr(result)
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
        {"status": 201, "json": orange.initiation("P 1")},
        {"status": 201, "json": {**orange.initiation(), "payment_url": "javascript:alert(1)"}},
        {"status": 201, "json": {**orange.initiation(), "payment_url": "https://[bad"}},
        {"status": 201, "json": {**orange.initiation(), "payment_url": "https:foo"}},
        {"status": 201, "json": orange.initiation(notif_token=None)},
        {"status": 201, "json": orange.initiation(notif_token="trop-court")},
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
        {"json": {"status": "SUCCESS", "txnid": "T1"}},  # sans notre référence : pas une preuve
    ],
)
def test_an_unusable_status_answer_is_uncertain(adapter, http, answer):
    orange.mock_token(http)
    http.add(responses.POST, orange.STATUS_URL, **answer)

    with pytest.raises(ProviderUncertain):
        adapter.query_status(merchant_reference="BTK-7", amount=1_000, initiation_reference="P1")


def test_the_operator_names_the_reference_and_authenticates_by_token(adapter):
    assert adapter.new_initiation_reference() == ""
    assert adapter.uses_notification_token is True


def _read(adapter, body):
    return adapter.read_webhook(body, {})


def test_a_notification_is_read_without_any_phone_number(adapter):
    body = orange.notification(
        order_id="BTK-7", txnid="T1", amount="1000", currency="GNF", msisdn="+224622000000"
    )

    report = _read(adapter, body)

    assert (report.merchant_reference, report.state) == ("BTK-7", PaymentState.PAID)
    assert (report.transaction_reference, report.amount, report.currency) == ("T1", 1_000, "GNF")
    assert report.notification_token == orange.NOTIF_TOKEN
    assert "622000000" not in repr(report)
    assert orange.NOTIF_TOKEN not in repr(report)


def test_only_the_status_is_required_in_a_notification(adapter):
    report = _read(adapter, b'{"status": "SUCCESS"}')

    assert (report.notification_token, report.merchant_reference) == ("", "")
    assert (report.amount, report.currency) == (None, "")


@pytest.mark.parametrize(
    "body",
    [
        b"",
        b"<xml/>",
        b"[1]",
        b"\xff\xfe",
        b'{"notif_token": "x"}',
        b'{"status": 7}',
        b"[" * 10_000,
    ],
)
def test_a_signed_but_unreadable_notification_is_refused(adapter, body):
    with pytest.raises(WebhookUnreadableError):
        _read(adapter, body)


@pytest.mark.parametrize("amount", [10.5, True, "1 000", [1]])
def test_an_unreadable_amount_is_reported_as_wrong_not_absent(adapter, amount):
    assert _read(adapter, orange.notification(amount=amount)).amount == -1


def test_the_sandbox_currency_is_translated(settings, http):
    orange.configure(settings)
    settings.ORANGE_MONEY_CURRENCY = "OUV"
    adapter = providers.get_provider("orange_money")
    orange.mock_initiation(http)

    adapter.initiate(REQUEST)
    body = b'{"status": "SUCCESS", "currency": "OUV"}'

    assert json.loads(http.calls[1].request.body)["currency"] == "OUV"
    assert _read(adapter, body).currency == "GNF"


def test_a_redirection_is_never_followed(adapter, http):
    target = "https://ailleurs.example.test/paiement"
    orange.mock_initiation(http, status=302, headers={"Location": target})
    for method in (responses.GET, responses.POST):
        http.add(method, target, json=orange.initiation())

    with pytest.raises(ProviderUncertain):
        adapter.initiate(REQUEST)

    assert all(call.request.url != target for call in http.calls)


def test_a_call_ignores_the_environment_proxy_and_is_never_retried(monkeypatch):
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.example.test:3128")
    seen = []

    def send(self, request, **kwargs):
        seen.append((dict(kwargs["proxies"]), self.max_retries.total))
        answer = requests.Response()
        answer.status_code, answer._content, answer.url = 200, b"{}", request.url
        return answer

    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", send)

    post("https://orange.example.test/x", timeout=(1, 1))

    assert seen == [({}, 0)]
