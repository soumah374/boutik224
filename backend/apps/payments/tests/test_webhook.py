"""Notifications : un SIGNAL authentifié par jeton, jamais une preuve de paiement (BE-046)."""

import json
import logging
from datetime import timedelta

import pytest
import redis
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


def _order(pay_token=orange.PAY_TOKEN, notif_token=orange.NOTIF_TOKEN):
    order = PaymentOrderFactory()
    services.mark_pending(order.pk, initiation_reference=pay_token, notification_token=notif_token)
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


def test_a_notification_triggers_a_status_query_that_pays(api_client, http):
    order = _order()
    orange.mock_status(http, order)

    response = orange.deliver(api_client, order)

    assert (response.status_code, response.json()) == (200, {"status": "ok"})
    order.refresh_from_db()
    assert (order.status, order.provider_reference) == ("paid", "MP1.2.A3")
    assert (_events(), len(_queries(http))) == (1, 1)


def test_the_operator_reference_wins_over_the_notification(api_client, http):
    order = _order()
    orange.mock_status(http, order, txnid="VRAIE")

    orange.deliver(api_client, order, orange.notification(txnid="ANNONCEE"))

    order.refresh_from_db()
    assert order.provider_reference == "VRAIE"


def test_a_duplicate_gets_the_same_answer_and_has_no_effect(api_client, http):
    order = _order()
    orange.mock_status(http, order)

    first, second = orange.deliver(api_client, order), orange.deliver(api_client, order)

    assert (first.status_code, first.json()) == (second.status_code, second.json())
    assert (_events(), len(_queries(http))) == (1, 1)
    assert not PaymentAnomaly.objects.exists()


def test_without_a_payment_token_nothing_is_paid(api_client, http):
    order = _order(pay_token="")

    response = orange.deliver(api_client, order)

    assert (response.status_code, response.json()["code"]) == (503, "payment_unconfirmed")
    assert not http.calls
    _unchanged(order)


def test_a_notification_arriving_before_the_initiation_answer_changes_nothing(api_client, http):
    order = PaymentOrderFactory()
    api_client.force_authenticate(order.buyer)
    delivered = []

    def answer(request):
        delivered.append(orange.deliver(api_client, order).status_code)
        return 201, {}, json.dumps(orange.initiation("P1"))

    orange.mock_token(http)
    http.add_callback(responses.POST, orange.PAYMENT_URL, callback=answer)

    response = api_client.post(f"{ORDERS_URL}{order.pk}/pay/")

    assert (delivered, response.status_code, response.json()["status"]) == ([401], 200, "pending")
    assert not _queries(http)
    orange.mock_status(http, order)
    assert services.refresh_order_status(order.pk).status == "paid"  # l'interrogation tranche


def test_money_confirmed_after_expiry_is_accepted_and_flagged(api_client, http):
    order = _order()
    type(order).objects.filter(pk=order.pk).update(expires_at=timezone.now() - timedelta(1))
    orange.mock_status(http, order)

    assert orange.deliver(api_client, order).status_code == 200

    order.refresh_from_db()
    assert (order.status, order.paid_late) == ("paid", True)


@pytest.mark.parametrize("token", [None, "", "0" * 32, "é" * 20, "\ud800" * 20, 7])
def test_a_wrong_or_missing_token_is_refused_and_alerted(api_client, http, token, caplog):
    order = _order()
    before = _counted("invalid_notification_token")

    with caplog.at_level(logging.WARNING):
        response = orange.deliver(api_client, order, orange.notification(token=token))

    assert (response.status_code, response.json()["code"]) == (401, "invalid_notification_token")
    assert _counted("invalid_notification_token") == before + 1
    assert "payment_webhook_refused" in caplog.text
    assert orange.NOTIF_TOKEN not in caplog.text
    assert not http.calls
    _unchanged(order)


def test_the_token_of_another_order_or_an_unknown_order_are_refused_alike(api_client, http):
    order, other = _order(), _order("P2", "autre-jeton-0123456789abcdef")
    unknown = "/api/v1/payments/webhooks/orange_money/BTK-999999/"
    badly_named = "/api/v1/payments/webhooks/orange_money/n-importe/"

    answers = [
        orange.deliver(api_client, other),
        orange.deliver(api_client, order, path=unknown),
        orange.deliver(api_client, order, path=badly_named),
    ]

    assert {(r.status_code, r.json()["code"]) for r in answers} == {
        (401, "invalid_notification_token")
    }
    assert not http.calls


@pytest.mark.parametrize("token", [None, ""])
def test_an_order_never_started_accepts_no_notification(api_client, http, token):
    order = PaymentOrderFactory()

    response = orange.deliver(
        api_client, order, orange.notification(token=token, amount=order.amount + 1)
    )

    assert (response.status_code, response.json()["code"]) == (401, "invalid_notification_token")
    assert not http.calls
    assert not PaymentAnomaly.objects.exists()
    _unchanged(order, "created")


def test_a_notification_naming_another_order_is_refused(api_client, http):
    order = _order()

    response = orange.deliver(api_client, order, orange.notification(order_id="BTK-999999"))

    assert (response.status_code, response.json()["code"]) == (400, "unreadable_notification")
    _unchanged(order)


@pytest.mark.parametrize(
    ("fields", "code"),
    [
        ({"amount": 999}, "amount_mismatch"),
        ({"amount": 10.5}, "amount_mismatch"),
        ({"currency": "USD"}, "currency_mismatch"),
    ],
)
def test_a_wrong_amount_or_currency_is_refused_and_recorded(api_client, http, fields, code, caplog):
    order = _order()
    labels = {"kind": code}
    before = REGISTRY.get_sample_value("boutik_payment_anomaly_total", labels) or 0

    with caplog.at_level(logging.ERROR):
        response = orange.deliver(api_client, order, orange.notification(**fields))

    assert (response.status_code, response.json()["code"]) == (400, code)
    assert PaymentAnomaly.objects.get().kind == code
    assert REGISTRY.get_sample_value("boutik_payment_anomaly_total", labels) == before + 1
    assert "payment_anomaly" in caplog.text
    assert not http.calls
    _unchanged(order)


@pytest.mark.parametrize(
    ("answer", "code", "kind"),
    [
        ({"amount": 1}, "amount_mismatch", "amount_mismatch"),
        ({"currency": "USD"}, "currency_mismatch", "currency_mismatch"),
        ({"txnid": ""}, "unusable_confirmation", "unusable_confirmation"),
        ({"txnid": "MP/1"}, "unusable_confirmation", "unusable_confirmation"),
    ],
)
def test_an_incoherent_status_answer_is_refused_and_recorded(api_client, http, answer, code, kind):
    order = _order()
    orange.mock_status(http, order, **answer)

    response = orange.deliver(api_client, order)

    assert (response.status_code, response.json()["code"]) == (400, code)
    assert PaymentAnomaly.objects.get().kind == kind
    _unchanged(order)


def test_a_second_debit_on_a_paid_order_is_recorded_without_any_query(api_client, http):
    order = _order()
    services.mark_paid(order.pk, amount=order.amount, provider_reference="T1")

    response = orange.deliver(api_client, order, orange.notification(txnid="T2"))

    assert response.status_code == 409
    assert PaymentAnomaly.objects.get().kind == "second_payment"
    assert not http.calls


@pytest.mark.parametrize(
    "answer",
    [
        {"body": requests.exceptions.ReadTimeout()},
        {"status": 500},
        {"body": "<html>"},
        {"json": {"status": "PENDING"}},
        {"json": {"status": "SUCCESS", "txnid": "T1"}},  # sans notre référence
    ],
)
def test_without_a_conclusive_answer_nothing_changes(api_client, http, answer):
    order = _order()
    if answer.get("json", {}).get("status") == "PENDING":
        answer = {"json": {"status": "PENDING", "order_id": f"BTK-{order.pk}"}}
    orange.mock_token(http)
    http.add(responses.POST, orange.STATUS_URL, **answer)

    response = orange.deliver(api_client, order)

    assert (response.status_code, response.json()["code"]) == (503, "payment_unconfirmed")
    _unchanged(order)


@pytest.mark.parametrize("announced", ["SUCCESS", "FAILED"])
def test_a_failure_is_only_recorded_when_the_operator_says_so(api_client, http, announced):
    order = _order()
    orange.mock_status(http, order, status="FAILED")
    body = orange.notification(status=announced)

    response = orange.deliver(api_client, order, body)

    assert response.status_code == (200 if announced == "FAILED" else 503)
    _unchanged(order, "failed")


def test_an_announced_failure_contradicted_by_the_operator_pays(api_client, http):
    order = _order()
    orange.mock_status(http, order)

    response = orange.deliver(api_client, order, orange.notification(status="FAILED"))

    assert response.status_code == 200
    order.refresh_from_db()
    assert order.status == "paid"


@pytest.mark.parametrize("status", ["FAILED", "PENDING", "autre"])
def test_a_late_non_success_has_no_effect_on_a_paid_order(api_client, http, status):
    order = _order()
    services.mark_paid(order.pk, amount=order.amount, provider_reference="T1")

    response = orange.deliver(api_client, order, orange.notification(status=status))

    assert response.status_code == 200
    assert not http.calls


@pytest.mark.parametrize(
    ("answer", "code", "final"),
    [("SUCCESS", 200, "paid"), ("FAILED", 200, "failed"), ("PENDING", 503, "pending")],
)
def test_an_unknown_announced_status_is_settled_by_the_operator(
    api_client, http, answer, code, final
):
    order = _order()
    orange.mock_status(http, order, status=answer)

    response = orange.deliver(api_client, order, orange.notification("SUCCESSFULL"))

    order.refresh_from_db()
    assert (response.status_code, order.status) == (code, final)


def test_a_pending_signal_asks_nothing(api_client, http):
    order = _order()

    assert orange.deliver(api_client, order, orange.notification("PENDING")).status_code == 200
    assert not http.calls
    _unchanged(order)


def test_the_queries_of_one_order_are_limited(api_client, http, settings):
    settings.PAYMENT_WEBHOOK_ORDER_LIMIT = 2
    order, other = _order(), _order("P2", "autre-jeton-0123456789abcdef")
    orange.mock_token(http)
    http.add(responses.POST, orange.STATUS_URL, status=500)

    codes = [orange.deliver(api_client, order).status_code for _ in range(3)]

    assert codes == [503, 503, 429]
    assert len(_queries(http)) == 2
    body = orange.notification(token="autre-jeton-0123456789abcdef")
    assert orange.deliver(api_client, other, body).status_code == 503


def test_the_queries_triggered_from_one_address_are_limited(api_client, http, settings):
    settings.PAYMENT_WEBHOOK_IP_LIMIT = 1
    order, other = _order(), _order("P2", "autre-jeton-0123456789abcdef")
    orange.mock_token(http)
    http.add(responses.POST, orange.STATUS_URL, status=500)

    assert orange.deliver(api_client, order).status_code == 503
    body = orange.notification(token="autre-jeton-0123456789abcdef")
    assert orange.deliver(api_client, other, body).status_code == 429
    assert len(_queries(http)) == 1


def test_without_redis_no_query_is_triggered(api_client, http, monkeypatch):
    order = _order()

    def down(*args, **kwargs):
        raise redis.RedisError()

    monkeypatch.setattr(services, "hit", down)

    assert orange.deliver(api_client, order).status_code == 503
    assert not http.calls


def test_unreadable_body(api_client):
    response = orange.deliver(api_client, _order(), b"<xml/>")

    assert (response.status_code, response.json()["code"]) == (400, "unreadable_notification")


def test_an_oversized_body_is_refused_before_reading(api_client):
    response = orange.deliver(api_client, _order(), b"x" * 16_385)

    assert (response.status_code, response.json()["code"]) == (413, "payload_too_large")


def test_an_unconfigured_or_unknown_operator(api_client, settings):
    order = PaymentOrderFactory()
    settings.ORANGE_MONEY_MERCHANT_KEY = ""

    assert orange.deliver(api_client, order).status_code == 503
    unknown = orange.webhook_path(order, "inconnu")
    assert orange.deliver(api_client, order, path=unknown).status_code == 404
    assert api_client.get(orange.webhook_path(order)).status_code == 405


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
def test_the_source_address_list(api_client, http, settings, proxies, meta, expected):
    settings.ORANGE_MONEY_ALLOWED_IPS = ["203.0.113.0/24"]
    settings.TRUSTED_PROXY_COUNT = proxies
    order = _order()
    orange.mock_status(http, order)

    response = orange.deliver(api_client, order, **meta)

    assert response.status_code == expected
    if expected == 403:
        assert response.json()["code"] == "forbidden_source"
        _unchanged(order)


def test_neither_number_nor_secret_is_stored_or_logged(api_client, http, caplog):
    order = _order()
    orange.mock_status(http, order, msisdn="+224622000000")

    with caplog.at_level(logging.DEBUG):
        orange.deliver(api_client, order, orange.notification(amount=1, msisdn="+224622000000"))
        orange.deliver(api_client, order, orange.notification(msisdn="+224622000000"))

    stored = [*type(order).objects.values(), *PaymentAnomaly.objects.values()]
    seen = f"{stored}{caplog.text}"
    assert "622000000" not in seen
    assert orange.NOTIF_TOKEN not in seen


def test_neither_authentication_nor_the_anonymous_throttle_applies(api_client, http, settings):
    settings.API_THROTTLE_ANON_PER_MINUTE = 1
    order = _order()
    orange.mock_status(http, order)
    api_client.credentials(HTTP_AUTHORIZATION="Bearer faux")

    codes = [orange.deliver(api_client, order).status_code for _ in range(3)]

    assert codes == [200, 200, 200]


@pytest.mark.django_db(transaction=True)
def test_two_simultaneous_notifications_pay_once(http, monkeypatch):
    order = _order()
    orange.mock_status(http, order)
    orange.mock_status(http, order)
    monkeypatch.setattr(services, "_paid_anomaly", meeting(services._paid_anomaly))

    def deliver():
        services.handle_webhook(
            "orange_money", f"BTK-{order.pk}", orange.notification(), {}, "127.0.0.1"
        )
        return "ok"

    assert together(deliver, deliver) == ["ok", "ok"]
    assert _events() == 1


def test_a_success_announced_after_a_confirmed_failure_is_kept_for_reconciliation(api_client, http):
    order = _order()
    services.mark_failed(order.pk)  # le `pay_token` est effacé

    response = orange.deliver(api_client, order, orange.notification(txnid="TARDIVE"))

    assert response.status_code == 503
    anomaly = PaymentAnomaly.objects.get()
    assert (anomaly.kind, anomaly.provider_reference) == ("unusable_confirmation", "TARDIVE")
    assert not http.calls
    _unchanged(order, "failed")


@pytest.mark.parametrize("expired", [False, True])
def test_a_duplicate_failure_gets_the_same_answer(api_client, http, expired):
    order = _order()
    if expired:
        type(order).objects.filter(pk=order.pk).update(expires_at=timezone.now() - timedelta(1))
    orange.mock_status(http, order, status="FAILED")
    body = orange.notification(status="FAILED")

    answers = [orange.deliver(api_client, order, body).status_code for _ in range(2)]

    assert answers == [200, 200]
    assert len(_queries(http)) == 1


def test_an_unknown_status_on_a_failed_order_is_acknowledged_without_any_query(api_client, http):
    order = _order()
    services.mark_failed(order.pk)

    response = orange.deliver(api_client, order, orange.notification("SUCCESSFULL"))

    assert response.status_code == 200
    assert not http.calls
    _unchanged(order, "failed")
