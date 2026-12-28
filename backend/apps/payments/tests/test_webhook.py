"""Notifications Orange Money : signature, source, montant, doublons, confirmation (BE-046)."""

import json
import logging
from datetime import timedelta

import pytest
import requests
import responses
from django.utils import timezone
from prometheus_client import REGISTRY

from apps.core.models import OutboxEvent
from apps.payments import services
from apps.payments.models import PaymentAnomaly

from . import orange
from .factories import PaymentOrderFactory
from .helpers import ORDERS_URL
from .threads import meeting, together

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _configured(settings):
    orange.configure(settings)


@pytest.fixture
def http():
    with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
        yield mock


def _order(initiation_reference="PAYTOKEN1"):
    order = PaymentOrderFactory()
    services.mark_pending(order.pk, initiation_reference=initiation_reference)
    order.refresh_from_db()
    return order


def _events():
    return OutboxEvent.objects.filter(event_type="payment.order_paid").count()


def _queries(http):
    return [c for c in http.calls if c.request.url == orange.STATUS_URL]


def _counted(outcome):
    labels = {"operator": "orange_money", "outcome": outcome}
    return REGISTRY.get_sample_value("boutik_payment_webhook_total", labels) or 0


def _unchanged(order, status="pending"):
    order.refresh_from_db()
    assert (order.status, _events()) == (status, 0)


def test_a_valid_notification_is_confirmed_by_a_status_query_then_pays(api_client, http):
    order = _order()
    orange.mock_status(http, order)

    response = orange.deliver(api_client, orange.notification(order))

    assert (response.status_code, response.json()) == (200, {"status": "ok"})
    order.refresh_from_db()
    assert (order.status, order.provider_reference) == ("paid", "MP1.2.A3")
    assert _events() == 1
    assert len(_queries(http)) == 1


def test_a_duplicate_gets_the_same_answer_and_has_no_effect(api_client, http):
    order = _order()
    orange.mock_status(http, order)
    body = orange.notification(order)

    first, second = orange.deliver(api_client, body), orange.deliver(api_client, body)

    assert (first.status_code, first.json()) == (second.status_code, second.json())
    assert (_events(), len(_queries(http))) == (1, 1)
    assert not PaymentAnomaly.objects.exists()


def test_without_a_payment_token_the_signed_notification_is_enough(api_client, http):
    order = _order(initiation_reference="")

    assert orange.deliver(api_client, orange.notification(order)).status_code == 200

    order.refresh_from_db()
    assert order.status == "paid"
    assert not http.calls


def test_a_notification_arriving_before_the_initiation_answer(api_client, http):
    order = PaymentOrderFactory()
    api_client.force_authenticate(order.buyer)
    delivered = []

    def answer(request):
        delivered.append(orange.deliver(api_client, orange.notification(order)).status_code)
        return 201, {}, json.dumps({"pay_token": "P1", "payment_url": orange.PAY_PAGE})

    orange.mock_token(http)
    http.add_callback(responses.POST, orange.PAYMENT_URL, callback=answer)

    response = api_client.post(f"{ORDERS_URL}{order.pk}/pay/")

    assert (delivered, response.status_code, response.json()["status"]) == ([200], 200, "paid")
    order.refresh_from_db()
    assert (order.initiation_reference, order.provider_reference) == ("P1", "MP1.2.A3")


def test_money_confirmed_after_expiry_is_accepted_and_flagged(api_client, http):
    order = _order()
    type(order).objects.filter(pk=order.pk).update(expires_at=timezone.now() - timedelta(1))
    orange.mock_status(http, order)

    assert orange.deliver(api_client, orange.notification(order)).status_code == 200

    order.refresh_from_db()
    assert (order.status, order.paid_late) == ("paid", True)


@pytest.mark.parametrize("signed", ["", "0" * 64])
def test_a_wrong_signature_is_refused_and_alerted(api_client, http, signed, caplog):
    order = _order()
    before = _counted("invalid_signature")

    with caplog.at_level(logging.ERROR):
        response = orange.deliver(api_client, orange.notification(order), signed=signed)

    assert (response.status_code, response.json()["code"]) == (401, "invalid_signature")
    assert _counted("invalid_signature") == before + 1
    assert "payment_webhook_refused" in caplog.text
    assert orange.SECRET not in caplog.text
    assert not http.calls
    _unchanged(order)


@pytest.mark.parametrize(
    ("changes", "kind", "code"),
    [
        ({"amount": 999}, "amount_mismatch", "amount_mismatch"),
        ({"currency": "USD"}, "currency_mismatch", "currency_mismatch"),
        ({"currency": None}, "currency_mismatch", "currency_mismatch"),
        ({"amount": None}, "unusable_confirmation", "unusable_confirmation"),
        ({"txnid": None}, "unusable_confirmation", "unusable_confirmation"),
        ({"txnid": "MP/1"}, "unusable_confirmation", "unusable_confirmation"),
    ],
)
def test_an_incoherent_payment_is_refused_and_recorded(
    api_client, http, changes, kind, code, caplog
):
    order = _order()
    labels = {"kind": kind}
    before = REGISTRY.get_sample_value("boutik_payment_anomaly_total", labels) or 0

    with caplog.at_level(logging.ERROR):
        response = orange.deliver(api_client, orange.notification(order, **changes))

    assert (response.status_code, response.json()["code"]) == (400, code)
    assert PaymentAnomaly.objects.get().kind == kind
    assert REGISTRY.get_sample_value("boutik_payment_anomaly_total", labels) == before + 1
    assert "payment_anomaly" in caplog.text
    assert not http.calls
    _unchanged(order)


def test_a_second_debit_on_a_paid_order_is_recorded(api_client, http):
    order = _order()
    services.mark_paid(order.pk, amount=order.amount, provider_reference="T1")

    response = orange.deliver(api_client, orange.notification(order, txnid="T2"))

    assert response.status_code == 409
    assert PaymentAnomaly.objects.get().kind == "second_payment"


@pytest.mark.parametrize(
    "answer",
    [
        {"body": requests.exceptions.ReadTimeout()},
        {"status": 500},
        {"body": "<html>"},
        {"json": {"status": "PENDING"}},
        {"json": {"status": "FAILED"}},
        {"json": {"status": "SUCCESS", "txnid": "AUTRE"}},
    ],
)
def test_an_unconfirmed_notification_changes_nothing_and_asks_for_a_retry(api_client, http, answer):
    order = _order()
    orange.mock_token(http)
    http.add(responses.POST, orange.STATUS_URL, **answer)

    response = orange.deliver(api_client, orange.notification(order))

    assert (response.status_code, response.json()["code"]) == (503, "payment_unconfirmed")
    _unchanged(order)


def test_an_amount_contradicted_by_the_status_query_is_recorded(api_client, http):
    order = _order()
    orange.mock_status(http, order, amount=1)

    response = orange.deliver(api_client, orange.notification(order))

    assert response.json()["code"] == "amount_mismatch"
    assert PaymentAnomaly.objects.get().amount == 1
    _unchanged(order)


def test_a_failure_is_recorded_once_confirmed(api_client, http):
    order = _order()
    orange.mock_status(http, order, status="FAILED")
    body = orange.notification(order, status="FAILED")

    assert [orange.deliver(api_client, body).status_code for _ in range(2)] == [200, 200]

    _unchanged(order, "failed")


@pytest.mark.parametrize("status", ["FAILED", "PENDING", "autre"])
def test_a_late_non_success_has_no_effect_on_a_paid_order(api_client, http, status):
    order = _order()
    services.mark_paid(order.pk, amount=order.amount, provider_reference="T1")

    response = orange.deliver(api_client, orange.notification(order, status=status))

    assert response.status_code == 200
    order.refresh_from_db()
    assert order.status == "paid"
    assert not http.calls


@pytest.mark.parametrize("reference", ["BTK-999999", "BTK-x", "999", ""])
def test_an_unknown_order_is_not_found(api_client, reference):
    order = _order()

    response = orange.deliver(api_client, orange.notification(order, order_id=reference))

    assert response.status_code == 404
    _unchanged(order)


def test_a_notification_cannot_pay_an_order_of_another_operator(api_client):
    order = PaymentOrderFactory(operator="mtn_momo")

    assert orange.deliver(api_client, orange.notification(order)).status_code == 404
    _unchanged(order, "created")


def test_unreadable_body(api_client):
    response = orange.deliver(api_client, b"<xml/>")

    assert (response.status_code, response.json()["code"]) == (400, "unreadable_notification")


def test_an_oversized_body_is_refused_before_reading(api_client):
    response = orange.deliver(api_client, b"x" * 16_385)

    assert (response.status_code, response.json()["code"]) == (413, "payload_too_large")


def test_an_unconfigured_or_unknown_operator(api_client, settings):
    settings.ORANGE_MONEY_WEBHOOK_SECRET = ""
    order = PaymentOrderFactory()

    assert orange.deliver(api_client, orange.notification(order)).status_code == 503
    assert api_client.post("/api/v1/payments/webhooks/inconnu/").status_code == 404
    assert api_client.get(orange.WEBHOOK_PATH).status_code == 405


@pytest.mark.parametrize(
    ("proxies", "meta", "expected"),
    [
        (0, {"REMOTE_ADDR": "203.0.113.7"}, 200),
        (0, {"REMOTE_ADDR": "198.51.100.1"}, 403),
        (0, {"REMOTE_ADDR": "198.51.100.1", "HTTP_X_FORWARDED_FOR": "203.0.113.7"}, 403),
        (1, {"REMOTE_ADDR": "10.0.0.1", "HTTP_X_FORWARDED_FOR": "203.0.113.9"}, 200),
        (1, {"REMOTE_ADDR": "10.0.0.1", "HTTP_X_FORWARDED_FOR": "203.0.113.9, 8.8.8.8"}, 403),
    ],
)
def test_the_source_address_list(api_client, settings, proxies, meta, expected):
    settings.ORANGE_MONEY_ALLOWED_IPS = ["203.0.113.0/24"]
    settings.TRUSTED_PROXY_COUNT = proxies
    order = _order(initiation_reference="")

    response = orange.deliver(api_client, orange.notification(order), **meta)

    assert response.status_code == expected
    if expected == 403:
        assert response.json()["code"] == "forbidden_source"
        _unchanged(order)


def test_the_payer_number_is_neither_stored_nor_logged(api_client, http, caplog):
    order = _order(initiation_reference="")
    body = orange.notification(order, amount=1, msisdn="+224622000000")

    with caplog.at_level(logging.DEBUG):
        orange.deliver(api_client, body)
        orange.deliver(api_client, orange.notification(order, msisdn="+224622000000"))

    order.refresh_from_db()
    stored = [*type(order).objects.values(), *PaymentAnomaly.objects.values()]
    assert "622000000" not in f"{stored}{caplog.text}"


def test_neither_authentication_nor_the_anonymous_throttle_applies(api_client, settings):
    settings.API_THROTTLE_ANON_PER_MINUTE = 1
    order = _order(initiation_reference="")
    api_client.credentials(HTTP_AUTHORIZATION="Bearer faux")

    codes = [orange.deliver(api_client, orange.notification(order)).status_code for _ in range(3)]

    assert codes == [200, 200, 200]


@pytest.mark.django_db(transaction=True)
def test_two_simultaneous_notifications_pay_once(monkeypatch):
    order = _order(initiation_reference="")
    body = orange.notification(order)
    headers = {"X-Orange-Signature": orange.signature(body)}
    monkeypatch.setattr(services, "_paid_anomaly", meeting(services._paid_anomaly))

    def deliver():
        services.handle_webhook("orange_money", body, headers, "127.0.0.1")
        return "ok"

    assert together(deliver, deliver) == ["ok", "ok"]
    assert _events() == 1


def test_a_failure_notified_during_initiation_closes_the_payment(api_client, http):
    order = PaymentOrderFactory()
    api_client.force_authenticate(order.buyer)

    def answer(request):
        orange.deliver(api_client, orange.notification(order, status="FAILED"))
        return 201, {}, json.dumps({"pay_token": "P1", "payment_url": orange.PAY_PAGE})

    orange.mock_token(http)
    http.add_callback(responses.POST, orange.PAYMENT_URL, callback=answer)

    response = api_client.post(f"{ORDERS_URL}{order.pk}/pay/")

    assert (response.status_code, response.json()["code"]) == (409, "order_not_payable")
    order.refresh_from_db()
    assert (order.status, order.initiation_reference) == ("failed", "P1")
