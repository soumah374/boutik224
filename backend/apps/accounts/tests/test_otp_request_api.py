"""POST /api/v1/auth/otp/ : envoi, validation, quotas, anti-énumération."""

import json
from datetime import timedelta
from unittest import mock

import pytest
import redis
from django.db import connection
from django.test.utils import CaptureQueriesContext
from freezegun import freeze_time

from apps.accounts.models import User
from apps.core.sms import SmsDeliveryError
from apps.core.sms_providers import InMemorySmsSender

from .otp_helpers import OTHER_PHONE, PHONE, PHONE_VARIANTS, URL, code_in, request_otp

# Tout envoi de SMS écrit un SmsLog (BE-014) : accès base requis pour tout le module.
pytestmark = pytest.mark.django_db

# ---------------------------------------------------------------- envoi


def test_request_sends_one_sms_to_normalized_number_with_six_digit_code(api_client, sms_outbox):
    response = request_otp(api_client, "622 12 34 56")
    assert response.status_code == 202
    assert len(sms_outbox) == 1
    assert sms_outbox[0].to == "+224622123456"
    assert len(code_in(sms_outbox[0].message)) == 6


def test_sms_text_is_in_french_and_mentions_validity(api_client, sms_outbox):
    request_otp(api_client)
    message = sms_outbox[0].message
    assert "Boutik224" in message
    assert "code" in message.lower()
    assert "5 minutes" in message
    assert "Ne le partagez" in message
    assert len(message) <= 160


def test_sms_validity_follows_setting(api_client, sms_outbox, settings):
    settings.OTP_TTL_SECONDS = 600
    request_otp(api_client)
    assert "10 minutes" in sms_outbox[0].message


def test_response_is_compact_and_has_no_code(api_client, sms_outbox):
    response = request_otp(api_client)
    assert response.json() == {"expires_in": 300, "challenge_id": mock.ANY}
    assert code_in(sms_outbox[0].message) not in response.content.decode()


def test_zero_padded_code(api_client, sms_outbox):
    with mock.patch("apps.accounts.otp.secrets.randbelow", return_value=42) as randbelow:
        request_otp(api_client)
    randbelow.assert_called_once_with(1_000_000)
    assert code_in(sms_outbox[0].message) == "000042"


def test_codes_differ_between_requests(api_client, sms_outbox):
    codes = set()
    for index in range(3):
        request_otp(api_client, f"+22462200000{index}", ip=f"10.9.9.{index}")
        codes.add(code_in(sms_outbox[-1].message))
    assert len(codes) >= 2  # 3 tirages identiques sur 10^6 : probabilité ~1e-12


def test_authorization_header_is_ignored_public_endpoint(api_client, sms_outbox):
    response = request_otp(api_client, HTTP_AUTHORIZATION="Bearer jeton.invalide.xyz")
    assert response.status_code == 202


# ---------------------------------------------------------------- validation


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"phone": ""},
        {"phone": None},
        {"phone": 622123456},
        {"phone": ["+224622123456"]},
        {"phone": "abcdef"},
        {"phone": "+33612345678"},
        {"phone": "+224 300 00 00 00"},
        {"phone": "6" * 40},
    ],
)
def test_invalid_phone_is_400_in_common_format(api_client, sms_outbox, payload):
    response = api_client.post(URL, payload, format="json", REMOTE_ADDR="10.1.1.1")
    assert response.status_code == 400
    body = response.json()
    assert body["code"] == "validation_error"
    assert set(body) == {"code", "message", "details"}
    assert "phone" in body["details"]
    assert sms_outbox == []


def test_invalid_phone_message_does_not_echo_input(api_client):
    response = api_client.post(URL, {"phone": "+33612345678"}, format="json")
    assert "33612345678" not in response.content.decode()


def test_get_is_405_in_common_format(api_client):
    response = api_client.get(URL)
    assert response.status_code == 405
    assert set(response.json()) == {"code", "message", "details"}


def test_malformed_json_is_400(api_client):
    response = api_client.post(URL, "{pas du json", content_type="application/json")
    assert response.status_code == 400
    assert response.json()["code"] == "parse_error"


# ---------------------------------------------------------------- quota par numéro


def test_fourth_request_in_window_is_429_rate_limited_with_retry_after(api_client, sms_outbox):
    with freeze_time("2026-01-01 12:00:00") as clock:
        statuses = []
        for _ in range(3):
            statuses.append(request_otp(api_client).status_code)
            clock.tick(timedelta(seconds=10))
        fourth = request_otp(api_client)
    assert statuses == [202, 202, 202]
    assert fourth.status_code == 429
    body = fourth.json()
    assert body["code"] == "rate_limited"
    assert set(body) == {"code", "message", "details"}
    assert fourth.headers["Retry-After"] == "870"
    assert body["details"] == {"retry_after": 870}
    assert len(sms_outbox) == 3  # aucun SMS pour la 4e demande


def test_phone_quota_is_per_number(api_client):
    for _ in range(4):
        request_otp(api_client, PHONE)
    assert request_otp(api_client, OTHER_PHONE).status_code == 202


def test_phone_quota_resets_after_window(api_client):
    with freeze_time("2026-01-01 12:00:00") as clock:
        for _ in range(4):
            request_otp(api_client)
        assert request_otp(api_client).status_code == 429
        clock.tick(timedelta(minutes=15, seconds=1))
        assert request_otp(api_client).status_code == 202


def test_same_number_in_different_formats_shares_quota(api_client):
    statuses = [request_otp(api_client, variant).status_code for variant in PHONE_VARIANTS]
    assert statuses == [202, 202, 202, 429]


def test_phone_quota_is_set_by_setting(api_client, settings):
    settings.OTP_PHONE_LIMIT = 1
    assert request_otp(api_client).status_code == 202
    assert request_otp(api_client).status_code == 429


def test_phone_quota_applies_regardless_of_ip(api_client):
    for index in range(3):
        request_otp(api_client, ip=f"10.2.2.{index}")
    assert request_otp(api_client, ip="10.2.2.99").status_code == 429


# ---------------------------------------------------------------- quota par IP


def _distinct_phones(count):
    return [f"+22462200{index:04d}" for index in range(count)]


def test_eleventh_request_per_hour_from_one_ip_is_429(api_client, sms_outbox):
    statuses = [request_otp(api_client, phone).status_code for phone in _distinct_phones(11)]
    assert statuses == [202] * 10 + [429]
    assert len(sms_outbox) == 10


def test_ip_quota_error_format_and_retry_after(api_client):
    with freeze_time("2026-01-01 12:00:00"):
        for phone in _distinct_phones(10):
            request_otp(api_client, phone)
        response = request_otp(api_client, "+224622999999")
    assert response.status_code == 429
    assert response.json()["code"] == "rate_limited"
    assert response.headers["Retry-After"] == "3600"


def test_other_ip_is_not_affected(api_client):
    for phone in _distinct_phones(11):
        request_otp(api_client, phone, ip="10.3.3.3")
    assert request_otp(api_client, "+224622999999", ip="10.4.4.4").status_code == 202


def test_ip_quota_resets_after_window(api_client):
    with freeze_time("2026-01-01 12:00:00") as clock:
        for phone in _distinct_phones(11):
            request_otp(api_client, phone)
        clock.tick(timedelta(hours=1, seconds=1))
        assert request_otp(api_client, "+224622999999").status_code == 202


def test_invalid_requests_also_consume_ip_quota(api_client):
    for _ in range(10):
        assert request_otp(api_client, "abc").status_code == 400
    assert request_otp(api_client, PHONE).status_code == 429


def test_rejected_by_ip_does_not_consume_phone_quota(api_client, settings):
    settings.OTP_IP_LIMIT = 1
    request_otp(api_client, OTHER_PHONE, ip="10.5.5.5")
    assert request_otp(api_client, PHONE, ip="10.5.5.5").status_code == 429
    settings.OTP_IP_LIMIT = 10
    for _ in range(3):
        assert request_otp(api_client, PHONE, ip="10.6.6.6").status_code == 202


def test_forwarded_for_is_ignored_without_trusted_proxy(api_client, settings):
    settings.TRUSTED_PROXY_COUNT = 0
    for index, phone in enumerate(_distinct_phones(11)):
        response = request_otp(
            api_client, phone, ip="10.7.7.7", HTTP_X_FORWARDED_FOR=f"8.8.8.{index}"
        )
    assert response.status_code == 429


def test_forwarded_for_is_used_behind_trusted_proxy(api_client, settings):
    settings.TRUSTED_PROXY_COUNT = 1
    statuses = [
        request_otp(
            api_client, phone, ip="10.7.7.7", HTTP_X_FORWARDED_FOR=f"6.6.6.6, 8.8.8.{index % 2}"
        ).status_code
        for index, phone in enumerate(_distinct_phones(12))
    ]
    # 6 demandes par IP client (8.8.8.0 et 8.8.8.1) : aucune n'atteint 10.
    assert statuses == [202] * 12


def test_spoofed_prefix_does_not_dodge_ip_quota_behind_trusted_proxy(api_client, settings):
    settings.TRUSTED_PROXY_COUNT = 1
    for index, phone in enumerate(_distinct_phones(11)):
        response = request_otp(
            api_client, phone, ip="10.7.7.7", HTTP_X_FORWARDED_FOR=f"7.7.7.{index}, 8.8.8.8"
        )
    assert response.status_code == 429


# ---------------------------------------------------------------- anti-énumération


@pytest.mark.django_db
def test_response_is_identical_whether_account_exists_or_not(api_client, sms_outbox):
    User.objects.create_user(PHONE)
    with CaptureQueriesContext(connection) as with_account:
        known = request_otp(api_client, PHONE, ip="10.8.8.1")
    with CaptureQueriesContext(connection) as without_account:
        unknown = request_otp(api_client, OTHER_PHONE, ip="10.8.8.2")

    assert known.status_code == unknown.status_code == 202
    known_body, unknown_body = known.json(), unknown.json()
    assert known_body.pop("challenge_id") != unknown_body.pop("challenge_id")  # aléatoire
    assert known_body == unknown_body
    ignored = {"X-Request-ID"}
    assert {k: v for k, v in known.headers.items() if k not in ignored} == {
        k: v for k, v in unknown.headers.items() if k not in ignored
    }
    # Même travail : un SMS dans les deux cas, les mêmes requêtes SQL (une seule écriture du
    # journal SmsLog, BE-014) et aucune lecture de la table des comptes.
    assert [m.to for m in sms_outbox] == [PHONE, OTHER_PHONE]
    assert len(with_account) == len(without_account)
    assert not [q for q in with_account.captured_queries if "accounts_user" in q["sql"]]
    assert not [q for q in without_account.captured_queries if "accounts_user" in q["sql"]]
    assert sms_outbox[0].message.replace(code_in(sms_outbox[0].message), "") == sms_outbox[
        1
    ].message.replace(code_in(sms_outbox[1].message), "")


@pytest.mark.django_db
def test_request_does_not_create_or_modify_accounts(api_client):
    request_otp(api_client, OTHER_PHONE)
    assert User.objects.count() == 0


# ---------------------------------------------------------------- pannes


def test_sms_provider_failure_is_202_and_discards_code_after_the_retries(api_client, monkeypatch):
    """BE-011-a : l'envoi est en arrière-plan, la réponse ne dépend plus du fournisseur."""

    class Failing:
        def send(self, to, message, *, purpose):
            raise SmsDeliveryError("fournisseur indisponible")

    monkeypatch.setattr("apps.core.sms_service.get_sms_provider", lambda: Failing())
    response = request_otp(api_client)
    assert response.status_code == 202
    assert response.json() == {"expires_in": 300, "challenge_id": mock.ANY}
    from apps.core.redis_client import get_redis

    assert list(get_redis().keys("otp:code:*")) == []


def test_failed_send_still_consumes_quota(api_client, monkeypatch):
    class Failing:
        def send(self, to, message, *, purpose):
            raise SmsDeliveryError("x")

    monkeypatch.setattr("apps.core.sms_service.get_sms_provider", lambda: Failing())
    for _ in range(3):
        assert request_otp(api_client).status_code == 202
    assert request_otp(api_client).status_code == 429


def test_redis_down_fails_closed_with_503(api_client, sms_outbox):
    broken = mock.Mock()
    broken.pipeline.side_effect = redis.ConnectionError("down")
    with mock.patch("apps.core.rate_limit.get_redis", return_value=broken):
        response = request_otp(api_client)
    assert response.status_code == 503
    assert response.json()["code"] == "otp_unavailable"
    assert sms_outbox == []


def test_in_memory_sender_is_the_configured_sender(settings):
    assert settings.SMS_PROVIDERS == ["memory"]
    assert InMemorySmsSender.sent == []


def test_response_body_is_json(api_client):
    response = request_otp(api_client)
    assert response["Content-Type"].startswith("application/json")
    json.loads(response.content)


def test_failure_to_discard_code_after_sms_failure_does_not_break_the_response(
    api_client, monkeypatch
):
    class Failing:
        def send(self, to, message, *, purpose):
            raise SmsDeliveryError("x")

    def broken_discard(phone_hash, challenge_id):
        raise redis.ConnectionError("down")

    monkeypatch.setattr("apps.core.sms_service.get_sms_provider", lambda: Failing())
    monkeypatch.setattr("apps.accounts.services.otp.discard_sms_code", broken_discard)
    assert request_otp(api_client).status_code == 202
