"""MTN MoMo (BE-047) : mêmes familles de tests que BE-046, appels simulés.

Nominal : lancement, rappel valide, interrogation. Alternatifs : second lancement, résultat inconnu
repris par interrogation, refus. Erreurs : opérateur indisponible, réponse illisible. Sécurité :
rappel forgé, montant faux, numéro du payeur jamais conservé, quota par numéro. Limites : doublon.
"""

import io
import json
import logging
import uuid

import pytest
import redis
import requests
import responses
from django.db import connection

from apps.core.exceptions import DomainError
from apps.core.log_filters import RedactingJsonFormatter, RedactionFilter, redact_text
from apps.core.models import OutboxEvent
from apps.payments import providers, services
from apps.payments.errors import PaymentUnconfirmedError
from apps.payments.models import PaymentAnomaly
from apps.payments.providers.base import InitiationRequest

from . import momo, orange
from .factories import PaymentOrderFactory
from .helpers import ORDERS_URL
from .threads import together

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _configured(settings):
    momo.configure(settings)


@pytest.fixture
def http():
    with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
        yield mock


@pytest.fixture
def order(api_client):
    order = PaymentOrderFactory(operator="mtn_momo")
    api_client.force_authenticate(order.buyer)
    return order


@pytest.fixture
def started(api_client, order, http):
    momo.mock_request(http)
    assert pay(api_client, order).status_code == 200
    order.refresh_from_db()
    return order


def pay(client, order, phone=momo.PAYER):
    body = {} if phone is None else {"payer_phone": phone}
    return client.post(f"{ORDERS_URL}{order.pk}/pay/", body, format="json")


def sent(http):
    return [c.request for c in http.calls if c.request.url == momo.REQUEST_URL]


def paid_events():
    return OutboxEvent.objects.filter(event_type="payment.order_paid").count()


# ------------------------------------------------------------------------------- lancement
def test_the_request_is_pushed_to_the_phone_with_server_values(api_client, order, http):
    momo.mock_request(http)

    response = pay(api_client, order, "664 90 01 11")

    assert response.status_code == 200, response.json()
    assert (response.json()["status"], response.json()["payment_url"]) == ("pending", "")
    (request,) = sent(http)
    reference = momo.reference_of(order)
    assert str(uuid.UUID(reference, version=4)) == reference
    assert json.loads(request.body) == {
        "amount": str(order.amount),
        "currency": "GNF",
        "externalId": f"BTK-{order.pk}",
        "payer": {"partyIdType": "MSISDN", "partyId": momo.PAYER[1:]},
        "payerMessage": "Boutik224",
        "payeeNote": f"BTK-{order.pk}",
    }
    assert request.headers["X-Reference-Id"] == reference
    assert request.headers["X-Target-Environment"] == "mtnfactice"
    assert request.headers["Ocp-Apim-Subscription-Key"] == "abonnement-factice"
    assert request.headers["Authorization"] == "Bearer jeton-factice"
    callback = f"https://boutik224.test{momo.callback_path(reference)}"
    assert request.headers["X-Callback-Url"] == callback
    token = http.calls[0].request
    assert token.headers["Authorization"].startswith("Basic ")
    assert token.headers["X-Target-Environment"] == "mtnfactice"
    assert not token.body


def test_asking_again_sends_nothing_and_does_not_report_a_problem(api_client, started, http):
    response = pay(api_client, started)

    assert (response.status_code, response.json()["status"]) == (200, "pending")
    assert len(sent(http)) == 1


@pytest.mark.parametrize("phone", [None, "", "abc", "+33612345678", "\u0000", "6" * 60])
def test_a_missing_or_wrong_payer_number_leaves_the_order_payable(api_client, order, http, phone):
    response = pay(api_client, order, phone)

    assert (response.status_code, response.json()["code"]) == (400, "validation_error")
    assert "payer_phone" in response.json()["details"]
    assert not http.calls
    momo.mock_request(http)
    assert pay(api_client, order).status_code == 200


@pytest.mark.parametrize("status", [400, 401, 403, 500])
def test_no_token_means_nothing_was_sent(api_client, order, http, status):
    http.add(responses.POST, momo.TOKEN_URL, status=status)

    response = pay(api_client, order)

    assert (response.status_code, response.json()["code"]) == (502, "payment_initiation_failed")
    order.refresh_from_db()
    assert order.status == "failed"
    assert not sent(http)


def test_a_refusal_fails_the_order(api_client, order, http):
    momo.mock_request(http, status=400, json={"code": "PAYER_NOT_FOUND"})

    assert pay(api_client, order).json()["code"] == "payment_initiation_failed"
    order.refresh_from_db()
    assert order.status == "failed"


@pytest.mark.parametrize(
    "answer", [{"body": requests.exceptions.ReadTimeout()}, {"status": 409}, {"status": 500}]
)
def test_an_unknown_result_is_never_sent_twice_but_stays_queryable(api_client, order, http, answer):
    momo.mock_request(http, **answer)

    for _ in range(2):
        response = pay(api_client, order)
        assert response.json()["code"] == "payment_initiation_unknown"
    assert len(sent(http)) == 1
    momo.mock_status(http, order)
    assert services.refresh_order_status(order.pk).status == "paid"


@pytest.mark.parametrize("name", list(momo.SETTINGS))
def test_an_unconfigured_operator_is_absent(settings, name):
    assert providers.get_provider("mtn_momo") is not None
    setattr(settings, name, "")
    assert providers.get_provider("mtn_momo") is None


# ------------------------------------------------------------------------- numéro du payeur
def test_the_payer_number_is_never_kept_nor_logged(api_client, order, http, caplog):
    momo.mock_request(http, body=requests.exceptions.ReadTimeout())
    with caplog.at_level(logging.DEBUG):
        response = pay(api_client, order)

    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT row_to_json(o)::text FROM payments_paymentorder o WHERE id=%s", [order.pk]
        )
        stored = cursor.fetchone()[0]
    request = InitiationRequest("r", 1, "GNF", "", "", "", payer_phone=momo.PAYER)
    for text in (stored, caplog.text, response.content.decode(), repr(request)):
        assert "664900111" not in text
        assert "factice" not in text


def test_a_number_cannot_be_harassed_by_several_accounts(api_client, http, settings):
    settings.PAYMENT_PAYER_LIMIT = 2
    momo.mock_request(http)
    answers = []
    for _ in range(3):
        order = PaymentOrderFactory(operator="mtn_momo")
        api_client.force_authenticate(order.buyer)
        answers.append(pay(api_client, order))

    assert [a.status_code for a in answers] == [200, 200, 429]
    assert len(sent(http)) == 2
    order.refresh_from_db()
    assert order.status == "created"


def test_asking_again_does_not_use_the_quota_of_the_number(api_client, started, http, settings):
    settings.PAYMENT_PAYER_LIMIT = 2
    for _ in range(3):
        assert pay(api_client, started).status_code == 200


def test_without_redis_no_request_is_pushed(api_client, order, http, monkeypatch):
    def broken(*args, **kwargs):
        raise redis.ConnectionError("panne")

    monkeypatch.setattr(services, "hit", broken)
    response = pay(api_client, order)

    assert (response.status_code, response.json()["code"]) == (503, "operator_unavailable")
    order.refresh_from_db()
    assert order.status == "created"
    assert not http.calls


# ----------------------------------------------------------------------------------- rappel
@pytest.mark.parametrize("method", ["PUT", "POST"])
def test_a_valid_callback_pays_the_order_once(api_client, started, http, method):
    momo.mock_status(http, started)
    reference = momo.reference_of(started)
    api_client.force_authenticate(None)

    for _ in range(2):  # doublon sans effet
        response = momo.deliver(api_client, reference, momo.report(started), method)
        assert response.status_code == 200, response.json()

    started.refresh_from_db()
    assert (started.status, started.provider_reference) == ("paid", "363440463")
    assert paid_events() == 1
    assert not PaymentAnomaly.objects.exists()


def test_a_forged_callback_is_refused_without_any_call(api_client, started, http, caplog):
    before = len(http.calls)
    for reference in (str(uuid.uuid4()), f"BTK-{started.pk}", "BTK-999999", "x"):
        response = momo.deliver(api_client, reference, momo.report(started))
        assert (response.status_code, response.json()["code"]) == (
            401,
            "invalid_notification_token",
        )

    assert len(http.calls) == before
    assert "payment_webhook_refused" in caplog.text
    started.refresh_from_db()
    assert started.status == "pending"


def test_a_callback_alone_never_pays(api_client, started, http):
    momo.mock_status(http, started, "PENDING", financialTransactionId=None)

    response = momo.deliver(api_client, momo.reference_of(started), momo.report(started))

    assert (response.status_code, response.json()["code"]) == (503, "payment_unconfirmed")
    started.refresh_from_db()
    assert started.status == "pending"


def test_a_wrong_announced_amount_is_refused_and_recorded(api_client, started, http):
    before = len(http.calls)
    body = momo.report(started, amount="1")

    response = momo.deliver(api_client, momo.reference_of(started), body)

    assert (response.status_code, response.json()["code"]) == (400, "amount_mismatch")
    assert PaymentAnomaly.objects.get().kind == "amount_mismatch"
    assert len(http.calls) == before


def test_a_callback_of_another_order_is_refused(api_client, started, http):
    body = momo.report(started, externalId="BTK-999999")

    response = momo.deliver(api_client, momo.reference_of(started), body)

    assert response.json()["code"] == "unreadable_notification"


def test_a_failure_is_confirmed_by_the_operator(api_client, started, http):
    momo.mock_status(http, started, "FAILED", reason="PAYER_LIMIT_REACHED")
    reference = momo.reference_of(started)

    for _ in range(2):
        response = momo.deliver(api_client, reference, momo.report(started, "FAILED"))
        assert response.status_code == 200

    started.refresh_from_db()
    assert (started.status, started.initiation_reference) == ("failed", "")


@pytest.mark.parametrize("body", [b"", b"[]", b"{", b'{"status": 1}', b"{}"])
def test_an_unreadable_callback(api_client, started, body):
    response = momo.deliver(api_client, momo.reference_of(started), body)

    assert (response.status_code, response.json()["code"]) == (400, "unreadable_notification")


def test_a_source_outside_the_list_is_refused(api_client, started, settings):
    settings.MTN_MOMO_ALLOWED_IPS = ["203.0.113.0/24"]

    response = momo.deliver(api_client, momo.reference_of(started), momo.report(started))

    assert (response.status_code, response.json()["code"]) == (403, "forbidden_source")


# ---------------------------------------------------------------------------- interrogation
@pytest.mark.parametrize("amount", ["1000", "1000.0", "1000.00", 1000])
def test_the_amount_may_carry_empty_decimals(started, http, amount):
    momo.mock_status(http, started, amount=amount)

    assert services.refresh_order_status(started.pk).status == "paid"
    request = http.calls[-1].request
    assert (request.method, request.headers["X-Target-Environment"]) == ("GET", "mtnfactice")


@pytest.mark.parametrize(
    ("changes", "kind"),
    [
        ({"amount": "999"}, "amount_mismatch"),
        ({"amount": "1000.5"}, "unusable_confirmation"),
        ({"amount": "NaN"}, "unusable_confirmation"),
        ({"amount": "1e3"}, "unusable_confirmation"),
        ({"amount": None}, "unusable_confirmation"),
        ({"currency": "EUR"}, "currency_mismatch"),
        ({"currency": None}, "currency_mismatch"),
        ({"financialTransactionId": None}, "unusable_confirmation"),
    ],
)
def test_an_incoherent_success_pays_nothing_and_is_recorded(started, http, changes, kind):
    momo.mock_status(http, started, **changes)

    with pytest.raises(DomainError):
        services.refresh_order_status(started.pk)

    started.refresh_from_db()
    assert started.status == "pending"
    assert PaymentAnomaly.objects.get().kind == kind


@pytest.mark.parametrize("status", ["PENDING", "CREATED", "?"])
def test_an_unsettled_status_changes_nothing(started, http, status):
    momo.mock_status(http, started, status)
    assert services.refresh_order_status(started.pk).status == "pending"


@pytest.mark.parametrize(
    "answer",
    [
        {"status": 404},
        {"status": 500},
        {"status": 200, "body": "<html>"},
        {"status": 200, "json": {"status": "SUCCESSFUL"}},
        {"body": requests.exceptions.ConnectTimeout()},
    ],
)
def test_no_usable_answer_changes_nothing(started, http, answer):
    momo.mock_token(http)
    http.add(responses.GET, f"{momo.REQUEST_URL}/{momo.reference_of(started)}", **answer)

    with pytest.raises(PaymentUnconfirmedError):
        services.refresh_order_status(started.pk)

    started.refresh_from_db()
    assert started.status == "pending"


def test_the_sandbox_currency_is_translated(started, http, settings):
    settings.MTN_MOMO_CURRENCY = "EUR"
    momo.mock_status(http, started, currency="EUR")

    assert services.refresh_order_status(started.pk).status == "paid"


# --------------------------------------------------------------------- suites de la revue QA
@pytest.fixture
def production_logs():
    """Tout ce que la production écrirait : filtre et format réels, sur le journal racine."""
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.addFilter(RedactionFilter())
    handler.setFormatter(RedactingJsonFormatter())
    loggers = [logging.getLogger(name) for name in ("", "django", "django.request", "boutik224")]
    for logger in loggers:
        logger.addHandler(handler)
    yield stream
    for logger in loggers:
        logger.removeHandler(handler)


def test_the_callback_reference_is_never_logged(api_client, started, http, production_logs):
    momo.mock_status(http, started, "PENDING")
    reference = momo.reference_of(started)

    assert momo.deliver(api_client, reference, momo.report(started)).status_code == 503
    logging.getLogger("django").error('GET /collection/v1_0/requesttopay/%s HTTP/1.1"', reference)

    written = production_logs.getvalue()
    assert "/webhooks/mtn_momo/" in written
    assert reference not in written


def test_the_public_order_reference_stays_readable_in_the_logs():
    assert "BTK-12" in redact_text("/api/v1/payments/webhooks/orange_money/BTK-12/")


def test_a_success_after_a_confirmed_failure_is_kept_for_reconciliation(api_client, started, http):
    reference = momo.reference_of(started)
    momo.mock_status(http, started, "FAILED")
    assert momo.deliver(api_client, reference, momo.report(started, "FAILED")).status_code == 200

    response = momo.deliver(api_client, reference, momo.report(started))

    assert (response.status_code, response.json()["code"]) == (503, "payment_unconfirmed")
    anomaly = PaymentAnomaly.objects.get()
    assert (anomaly.kind, anomaly.provider_reference) == ("unusable_confirmation", "363440463")


def test_another_transaction_on_a_paid_order_is_kept(api_client, started, http):
    reference = momo.reference_of(started)
    momo.mock_status(http, started)
    assert momo.deliver(api_client, reference, momo.report(started)).status_code == 200

    other = momo.report(started, financialTransactionId="999")
    response = momo.deliver(api_client, reference, other)

    assert (response.status_code, response.json()["code"]) == (409, "payment_reference_conflict")
    assert PaymentAnomaly.objects.get().kind == "second_payment"
    assert paid_events() == 1


def test_a_numeric_transaction_reference_is_accepted(started, http):
    momo.mock_status(http, started, financialTransactionId=363440463)
    order = services.refresh_order_status(started.pk)
    assert (order.status, order.provider_reference) == ("paid", "363440463")


@pytest.mark.parametrize("phone", ["", "abc"])
def test_orange_money_ignores_the_payer_number(api_client, http, settings, phone):
    orange.configure(settings)
    orange.mock_initiation(http)
    order = PaymentOrderFactory()
    api_client.force_authenticate(order.buyer)
    assert pay(api_client, order, phone).status_code == 200


def test_an_address_without_tls_is_refused(settings):
    settings.DEBUG = False
    settings.MTN_MOMO_BASE_URL = "http://momo.example.test"
    assert providers.get_provider("mtn_momo") is None


@pytest.mark.django_db(transaction=True)
def test_two_simultaneous_requests_push_once_outside_any_transaction(http):
    order = PaymentOrderFactory(operator="mtn_momo")
    in_transaction = []

    def answer(request):
        in_transaction.append(connection.in_atomic_block)
        return 202, {}, ""

    momo.mock_token(http)
    http.add_callback(responses.POST, momo.REQUEST_URL, callback=answer)

    def start():
        return services.pay_order(order.buyer_id, order.pk, payer_phone=momo.PAYER)

    together(start, start)

    assert in_transaction == [False]


def test_the_quota_counts_every_way_of_writing_a_number(api_client, http, settings):
    settings.PAYMENT_PAYER_LIMIT = 1
    momo.mock_request(http)
    codes = []
    for phone in ("+224664900111", "664 90 01 11"):
        order = PaymentOrderFactory(operator="mtn_momo")
        api_client.force_authenticate(order.buyer)
        codes.append(pay(api_client, order, phone).status_code)
    assert codes == [200, 429]
