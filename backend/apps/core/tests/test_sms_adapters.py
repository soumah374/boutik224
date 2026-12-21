"""Adaptateurs HTTP SMS (agrégateur, opérateur) : mapping, timeouts, classification des erreurs.

Contrats HYPOTHÉTIQUES (aucune API réelle spécifiée) : ces tests figent le mapping isolé dans
chaque adaptateur ; à recaler sur le contrat du fournisseur retenu.
"""

import json

import pytest
import requests
import responses
from django.core.exceptions import ImproperlyConfigured

from apps.core.sms import SmsPermanentError, SmsStatus, SmsTemporaryError
from apps.core.sms_adapters import AggregatorSmsProvider, OperatorSmsProvider
from apps.core.tests.sms_helpers import (
    AGG_BASE,
    AGG_KEY,
    AGG_SEND,
    CODE,
    OP_BASE,
    OP_KEY,
    OP_SEND,
    SENDER,
    TEXT,
    TO,
    agg_ok,
    op_ok,
)

pytestmark = pytest.mark.usefixtures("sms_http")

ADAPTERS = [
    pytest.param(AggregatorSmsProvider, AGG_SEND, id="aggregator"),
    pytest.param(OperatorSmsProvider, OP_SEND, id="operator"),
]


@responses.activate
def test_aggregator_sends_request_matching_the_mapping():
    agg_ok("agg-42", "queued")
    result = AggregatorSmsProvider().send(TO, TEXT, purpose="otp")
    assert (result.provider, result.provider_message_id, result.status, result.http_status) == (
        "aggregator",
        "agg-42",
        SmsStatus.QUEUED,
        200,
    )
    request = responses.calls[0].request
    assert request.method == "POST"
    assert request.url == AGG_SEND
    assert request.headers["Authorization"] == f"Bearer {AGG_KEY}"
    assert request.headers["Content-Type"].startswith("application/json")
    assert json.loads(request.body) == {"from": SENDER, "to": TO, "text": TEXT}
    assert AGG_KEY not in request.url


@responses.activate
def test_operator_sends_request_matching_the_mapping():
    op_ok("op-77", "ACCEPTED")
    result = OperatorSmsProvider().send(TO, TEXT, purpose="otp")
    assert (result.provider, result.provider_message_id, result.status, result.http_status) == (
        "operator",
        "op-77",
        SmsStatus.QUEUED,
        200,
    )
    request = responses.calls[0].request
    assert request.url == OP_SEND
    assert request.headers["X-Api-Key"] == OP_KEY
    assert "Authorization" not in request.headers
    assert json.loads(request.body) == {"sender": SENDER, "recipient": TO, "message": TEXT}


@pytest.mark.parametrize(("adapter", "url"), ADAPTERS)
@responses.activate
def test_explicit_timeouts_tls_verification_no_redirect_no_proxy(adapter, url):
    responses.post(url, json={"id": "x", "messageId": "x", "status": "queued", "state": "SENT"})
    adapter().send(TO, TEXT, purpose="otp")
    kwargs = responses.calls[0].request.req_kwargs
    expected = (1.5, 2.5) if adapter is AggregatorSmsProvider else (1.0, 3.0)
    assert kwargs["timeout"] == expected
    assert kwargs["verify"] is True


@pytest.mark.parametrize(("adapter", "url"), ADAPTERS)
@responses.activate
def test_redirect_is_not_followed_and_is_temporary(adapter, url):
    responses.post(url, status=302, headers={"Location": "https://evil.example.test/steal"})
    with pytest.raises(SmsTemporaryError) as excinfo:
        adapter().send(TO, TEXT, purpose="otp")
    assert len(responses.calls) == 1
    assert excinfo.value.http_status == 302


@pytest.mark.parametrize(("adapter", "url"), ADAPTERS)
@pytest.mark.parametrize("code", [500, 502, 503, 504, 429, 408, 401, 403])
@responses.activate
def test_provider_side_errors_are_temporary(adapter, url, code):
    responses.post(url, status=code, body=f"erreur {TEXT} {TO}")
    with pytest.raises(SmsTemporaryError) as excinfo:
        adapter().send(TO, TEXT, purpose="otp")
    assert excinfo.value.http_status == code
    assert len(responses.calls) == 1  # aucun retry implicite


@pytest.mark.parametrize(("adapter", "url"), ADAPTERS)
@pytest.mark.parametrize("code", [400, 404, 422])
@responses.activate
def test_validation_errors_are_permanent(adapter, url, code):
    responses.post(url, status=code, json={"error": f"numéro {TO} refusé"})
    with pytest.raises(SmsPermanentError) as excinfo:
        adapter().send(TO, TEXT, purpose="otp")
    assert excinfo.value.http_status == code
    assert excinfo.value.error_type == "http_4xx"


@pytest.mark.parametrize(("adapter", "url"), ADAPTERS)
@pytest.mark.parametrize(
    ("exception", "error_type"),
    [
        (requests.exceptions.ConnectTimeout(), "timeout"),
        (requests.exceptions.ReadTimeout(), "timeout"),
        (requests.exceptions.ConnectionError(f"boom {TO} {TEXT}"), "connection_error"),
        (requests.exceptions.SSLError(), "connection_error"),
        (requests.exceptions.ChunkedEncodingError(), "request_error"),
    ],
)
@responses.activate
def test_network_failures_are_temporary_and_typed(adapter, url, exception, error_type):
    responses.post(url, body=exception)
    with pytest.raises(SmsTemporaryError) as excinfo:
        adapter().send(TO, TEXT, purpose="otp")
    assert excinfo.value.error_type == error_type
    assert excinfo.value.http_status is None


@pytest.mark.parametrize(("adapter", "url"), ADAPTERS)
@pytest.mark.parametrize("body", ["pas du json", "[]", "{}", '{"id": ""}', '{"id": 12}'])
@responses.activate
def test_unusable_success_response_is_temporary(adapter, url, body):
    responses.post(url, status=200, body=body)
    with pytest.raises(SmsTemporaryError) as excinfo:
        adapter().send(TO, TEXT, purpose="otp")
    assert excinfo.value.error_type == "invalid_response"


@pytest.mark.parametrize(("adapter", "url"), ADAPTERS)
@responses.activate
def test_error_messages_never_contain_text_number_or_key(adapter, url):
    responses.post(url, status=500, body=f"{TEXT} {TO} {AGG_KEY} {OP_KEY}")
    with pytest.raises(SmsTemporaryError) as excinfo:
        adapter().send(TO, TEXT, purpose="otp")
    rendered = f"{excinfo.value!s} {excinfo.value!r}"
    for secret in (CODE, "622123456", AGG_KEY, OP_KEY, "votre code"):
        assert secret not in rendered


# ------------------------------------------------------------------ statut

AGG_STATUS = f"{AGG_BASE}/v1/messages/agg-1"
OP_STATUS = f"{OP_BASE}/sms/outbound/op-1"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("queued", SmsStatus.QUEUED),
        ("accepted", SmsStatus.QUEUED),
        ("sent", SmsStatus.SENT),
        ("submitted", SmsStatus.SENT),
        ("delivered", SmsStatus.DELIVERED),
        ("failed", SmsStatus.FAILED),
        ("rejected", SmsStatus.FAILED),
        ("undelivered", SmsStatus.FAILED),
        ("expired", SmsStatus.FAILED),
        ("quelque-chose-de-nouveau", SmsStatus.UNKNOWN),
    ],
)
@responses.activate
def test_aggregator_status_mapping(raw, expected):
    responses.get(AGG_STATUS, json={"status": raw})
    assert AggregatorSmsProvider().status("agg-1") == expected
    request = responses.calls[0].request
    assert request.headers["Authorization"] == f"Bearer {AGG_KEY}"
    assert request.req_kwargs["timeout"] == (1.5, 2.5)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("ACCEPTED", SmsStatus.QUEUED),
        ("SENT", SmsStatus.SENT),
        ("DELIVERED", SmsStatus.DELIVERED),
        ("FAILED", SmsStatus.FAILED),
        ("REJECTED", SmsStatus.FAILED),
        ("EXPIRED", SmsStatus.FAILED),
        ("???", SmsStatus.UNKNOWN),
    ],
)
@responses.activate
def test_operator_status_mapping(raw, expected):
    responses.get(OP_STATUS, json={"state": raw})
    assert OperatorSmsProvider().status("op-1") == expected
    assert responses.calls[0].request.headers["X-Api-Key"] == OP_KEY


@responses.activate
def test_status_with_missing_field_is_unknown():
    responses.get(AGG_STATUS, json={})
    assert AggregatorSmsProvider().status("agg-1") == SmsStatus.UNKNOWN


@responses.activate
def test_status_http_error_is_typed():
    responses.get(AGG_STATUS, status=503)
    with pytest.raises(SmsTemporaryError):
        AggregatorSmsProvider().status("agg-1")


@responses.activate
def test_message_id_is_url_quoted_in_status_path():
    responses.get(f"{AGG_BASE}/v1/messages/a%2Fb%3Fx%3D1", json={"status": "sent"})
    assert AggregatorSmsProvider().status("a/b?x=1") == SmsStatus.SENT


# ------------------------------------------------------------------ configuration


@pytest.mark.parametrize(
    "setting",
    [
        "SMS_AGGREGATOR_BASE_URL",
        "SMS_AGGREGATOR_API_KEY",
        "SMS_AGGREGATOR_SENDER_ID",
    ],
)
def test_missing_value_raises_explicit_error_naming_the_variable(settings, setting):
    setattr(settings, setting, "")
    with pytest.raises(ImproperlyConfigured, match=setting):
        AggregatorSmsProvider()


def test_operator_missing_value_raises_explicit_error(settings):
    settings.SMS_OPERATOR_API_KEY = ""
    with pytest.raises(ImproperlyConfigured, match="SMS_OPERATOR_API_KEY"):
        OperatorSmsProvider()


def test_plain_http_url_is_refused_outside_debug(settings):
    settings.DEBUG = False
    settings.SMS_AGGREGATOR_BASE_URL = "http://agg.example.test/api"
    with pytest.raises(ImproperlyConfigured, match="https"):
        AggregatorSmsProvider()


@pytest.mark.parametrize("value", [0, -1, "abc", None])
def test_timeouts_must_be_positive(settings, value):
    settings.SMS_AGGREGATOR_READ_TIMEOUT = value
    with pytest.raises(ImproperlyConfigured, match="SMS_AGGREGATOR_READ_TIMEOUT"):
        AggregatorSmsProvider()


def test_configuration_error_never_contains_the_api_key(settings):
    settings.SMS_AGGREGATOR_SENDER_ID = ""
    with pytest.raises(ImproperlyConfigured) as excinfo:
        AggregatorSmsProvider()
    assert AGG_KEY not in str(excinfo.value)


def test_unexpected_http_code_is_temporary():
    from apps.core.sms_adapters import HttpSmsProvider

    with pytest.raises(SmsTemporaryError) as excinfo:
        HttpSmsProvider._raise_for_status(199)
    assert excinfo.value.error_type == "http_unexpected"


def test_base_class_mapping_must_be_provided_by_each_adapter(settings):
    from apps.core.sms_adapters import HttpSmsProvider

    class Bare(HttpSmsProvider):
        name = "bare"
        setting_prefix = "SMS_AGGREGATOR"

    bare = Bare()
    for call in (
        lambda: bare._send_request(TO, TEXT),
        lambda: bare._parse_send({}),
        lambda: bare._status_request("x"),
        lambda: bare._parse_status({}),
    ):
        with pytest.raises(NotImplementedError):
            call()
