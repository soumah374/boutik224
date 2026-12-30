"""BE-061 : adaptateur FCM HTTP v1 (simulé) et configuration de production."""

import base64
import json
import logging
import time
from urllib.parse import parse_qs

import pytest
import requests
import responses
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from django.core.exceptions import ImproperlyConfigured
from freezegun import freeze_time

from apps.core.notifications import fcm

from .prod_env import import_prod

TOKEN_URL = "https://oauth2.googleapis.com/token"
SEND_URL = "https://fcm.googleapis.com/v1/projects/boutik-test/messages:send"
DEVICE = "fcm-device-token-APA91b"

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PEM = KEY.private_bytes(
    serialization.Encoding.PEM,
    serialization.PrivateFormat.PKCS8,
    serialization.NoEncryption(),
).decode()
EMAIL = "push@boutik-test.iam.gserviceaccount.com"


@pytest.fixture(autouse=True)
def configured(settings):
    settings.FCM_PROJECT_ID = "boutik-test"
    settings.FCM_CLIENT_EMAIL = EMAIL
    settings.FCM_PRIVATE_KEY = PEM.replace("\n", "\\n")  # comme dans une variable d'environnement
    fcm.reset_access_token()
    yield settings
    fcm.reset_access_token()


@pytest.fixture
def http():
    with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
        yield mock


def grant(http, value="ya29.access"):
    http.post(TOKEN_URL, json={"access_token": value, "expires_in": 3600})


def send():
    return fcm.send(
        DEVICE, title="Titre", body="Texte", data={"template": "listing_expired"}, key="n-7"
    )


def decode(part: str) -> bytes:
    return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))


@pytest.mark.parametrize("missing", ["FCM_PROJECT_ID", "FCM_CLIENT_EMAIL", "FCM_PRIVATE_KEY"])
def test_push_is_off_without_a_complete_configuration(configured, missing):
    assert fcm.is_configured() is True

    setattr(configured, missing, "")

    assert fcm.is_configured() is False


def test_the_access_token_is_asked_with_a_signed_service_account_assertion(http):
    grant(http)
    http.post(SEND_URL, json={"name": "projects/boutik-test/messages/1"})

    assert send() is fcm.Outcome.SENT

    form = parse_qs(http.calls[0].request.body)
    assert form["grant_type"] == ["urn:ietf:params:oauth:grant-type:jwt-bearer"]
    header, claims, signature = form["assertion"][0].split(".")
    assert json.loads(decode(header)) == {"alg": "RS256", "typ": "JWT"}
    content = json.loads(decode(claims))
    assert content["iss"] == EMAIL
    assert content["aud"] == TOKEN_URL
    assert content["scope"] == "https://www.googleapis.com/auth/firebase.messaging"
    assert content["exp"] - content["iat"] == 3600
    KEY.public_key().verify(
        decode(signature), f"{header}.{claims}".encode(), padding.PKCS1v15(), hashes.SHA256()
    )


@freeze_time("2026-12-28 12:00:00")
def test_the_message_follows_the_http_v1_format_with_bounded_delays(http):
    grant(http)
    http.post(SEND_URL, json={})

    send()

    request = http.calls[1].request
    assert request.headers["Authorization"] == "Bearer ya29.access"
    assert json.loads(request.body) == {
        "message": {
            "token": DEVICE,
            "notification": {"title": "Titre", "body": "Texte"},
            "data": {"template": "listing_expired"},
            # Un message en attente expire au bout d'un jour ; un doublon remplace le premier.
            "android": {"ttl": "86400s", "notification": {"tag": "n-7"}},
            "apns": {
                "headers": {
                    "apns-collapse-id": "n-7",
                    "apns-expiration": str(int(time.time()) + 86400),
                }
            },
            "webpush": {"headers": {"TTL": "86400"}, "notification": {"tag": "n-7"}},
        }
    }
    assert request.req_kwargs["timeout"] == (2.0, 4.0)


def test_the_access_token_is_reused_until_it_expires(http):
    grant(http)
    http.post(SEND_URL, json={})

    send()
    send()

    assert [c.request.url for c in http.calls].count(TOKEN_URL) == 1


def error(status, code=None, field=None):
    details = []
    if code:
        details.append(
            {"@type": "type.googleapis.com/google.firebase.fcm.v1.FcmError", "errorCode": code}
        )
    if field:
        details.append(
            {
                "@type": "type.googleapis.com/google.rpc.BadRequest",
                "fieldViolations": [{"field": field, "description": "x"}],
            }
        )
    return {"status": status, "json": {"error": {"code": status, "details": details}}}


@pytest.mark.parametrize(
    "reply, outcome",
    [
        (error(404, "UNREGISTERED"), fcm.Outcome.INVALID_TOKEN),
        (error(400, "INVALID_ARGUMENT", "message.token"), fcm.Outcome.INVALID_TOKEN),
        # Ni un message mal formé ni une mauvaise configuration ne suppriment de jeton.
        (error(400, "INVALID_ARGUMENT", "message.data"), fcm.Outcome.REJECTED),
        (error(404), fcm.Outcome.REJECTED),
        (error(403, "SENDER_ID_MISMATCH"), fcm.Outcome.REJECTED),
        (error(429, "QUOTA_EXCEEDED"), fcm.Outcome.UNAVAILABLE),
        (error(500, "INTERNAL"), fcm.Outcome.UNAVAILABLE),
        (error(503, "UNAVAILABLE"), fcm.Outcome.UNAVAILABLE),
        (error(401), fcm.Outcome.UNAVAILABLE),
        ({"status": 302, "headers": {"Location": "https://elsewhere.test"}}, "unavailable"),
        ({"status": 400, "body": "<html>"}, fcm.Outcome.REJECTED),
        ({"body": requests.ConnectTimeout()}, fcm.Outcome.UNAVAILABLE),
        ({"body": requests.ConnectionError()}, fcm.Outcome.UNAVAILABLE),
    ],
)
def test_replies_are_classified(http, reply, outcome):
    grant(http)
    http.post(SEND_URL, **reply)

    assert send() == fcm.Outcome(outcome)


def test_a_refused_access_token_is_asked_again(http):
    grant(http, "old")
    grant(http, "new")
    http.post(SEND_URL, status=401, json={})
    http.post(SEND_URL, json={})

    assert send() is fcm.Outcome.UNAVAILABLE
    assert send() is fcm.Outcome.SENT
    assert http.calls[-1].request.headers["Authorization"] == "Bearer new"


@pytest.mark.parametrize(
    "reply",
    [{"status": 400, "json": {"error": "invalid_grant"}}, {"json": {}}, {"body": "<html>"}],
)
def test_no_access_token_means_push_is_unavailable(http, reply):
    http.post(TOKEN_URL, **reply)

    assert send() is fcm.Outcome.UNAVAILABLE
    assert len(http.calls) == 1


def test_an_unreadable_private_key_is_an_outage_not_a_crash(configured, http):
    configured.FCM_PRIVATE_KEY = "not a key"

    assert send() is fcm.Outcome.UNAVAILABLE
    assert len(http.calls) == 0


def test_failures_are_logged_without_token_or_key(http, caplog):
    caplog.set_level(logging.DEBUG)
    grant(http)
    http.post(SEND_URL, **error(500))

    send()

    assert "fcm_send_failed" in caplog.text
    for secret in (DEVICE, "ya29.access", "PRIVATE KEY"):
        assert secret not in caplog.text


def test_a_refusal_that_is_not_about_the_token_is_logged_as_an_error(http, caplog):
    grant(http)
    http.post(SEND_URL, **error(403, "SENDER_ID_MISMATCH"))

    send()

    assert [r.levelname for r in caplog.records if r.message == "fcm_send_failed"] == ["ERROR"]


# ------------------------------------------------------------------ production
PROD_FCM = {
    "FCM_PROJECT_ID": "boutik224",
    "FCM_CLIENT_EMAIL": "push@boutik224.iam.gserviceaccount.com",
    "FCM_PRIVATE_KEY": PEM.replace("\n", "\\n"),
}


def test_production_starts_with_or_without_push(monkeypatch):
    for name in PROD_FCM:
        monkeypatch.delenv(name, raising=False)
    assert import_prod(monkeypatch).DEBUG is False
    assert import_prod(monkeypatch, **PROD_FCM).DEBUG is False


@pytest.mark.parametrize("missing", list(PROD_FCM))
def test_production_refuses_a_partial_configuration(monkeypatch, missing):
    with pytest.raises(ImproperlyConfigured, match="FCM_"):
        import_prod(monkeypatch, **{**PROD_FCM, missing: ""})


def test_production_refuses_an_unreadable_key_without_quoting_it(monkeypatch):
    with pytest.raises(ImproperlyConfigured, match="FCM_PRIVATE_KEY") as caught:
        import_prod(monkeypatch, **{**PROD_FCM, "FCM_PRIVATE_KEY": "s3cr3t-garbage"})

    assert "s3cr3t" not in str(caught.value)


def test_production_refuses_a_key_that_is_not_rsa(monkeypatch):
    other = (
        ec.generate_private_key(ec.SECP256R1())
        .private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
        .decode()
    )

    with pytest.raises(ImproperlyConfigured, match="FCM_PRIVATE_KEY"):
        import_prod(monkeypatch, **{**PROD_FCM, "FCM_PRIVATE_KEY": other})
