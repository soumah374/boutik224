"""Stockage Redis du code : HMAC seul, TTL, clé sans numéro, remplacement."""

import re

import pytest
from django.conf import settings as django_settings

from apps.core.crypto import blind_index
from apps.core.redis_client import get_redis

from .otp_helpers import OTHER_PHONE, PHONE, all_redis_content, code_in, expected_hash, request_otp

# Tout envoi de SMS écrit un SmsLog (BE-014) : accès base requis pour tout le module.
pytestmark = pytest.mark.django_db

KEY_PATTERN = re.compile(r"^otp:code:[0-9a-f]{64}$")


def _stored(phone=PHONE):
    return get_redis().hgetall(f"otp:code:{blind_index(phone)}")


def test_stored_value_is_hmac_of_sent_code_not_the_code(api_client, sms_outbox):
    request_otp(api_client)
    code = code_in(sms_outbox[0].message)
    stored = _stored()
    assert stored["hash"] != code
    assert stored["hash"] == expected_hash(PHONE, code)
    assert re.fullmatch(r"[0-9a-f]{64}", stored["hash"])


def test_hash_depends_on_secret_key_so_it_resists_offline_brute_force(api_client, sms_outbox):
    request_otp(api_client)
    code = code_in(sms_outbox[0].message)
    stored = _stored()["hash"]
    assert stored != expected_hash(PHONE, code, key="une-autre-cle-secrete-0123456789abcdef")
    # Un SHA-256 nu (sans clé) du code ne doit pas correspondre.
    import hashlib

    assert stored != hashlib.sha256(code.encode()).hexdigest()


def test_hash_is_bound_to_the_phone(api_client, sms_outbox):
    request_otp(api_client, PHONE, ip="10.0.1.1")
    code = code_in(sms_outbox[0].message)
    assert _stored()["hash"] != expected_hash(OTHER_PHONE, code)


def test_structure_has_attempt_counter_for_verification(api_client):
    request_otp(api_client)
    stored = _stored()
    assert stored["attempts"] == "0"
    assert int(stored["issued_at"]) > 0
    assert set(stored) == {"hash", "attempts", "issued_at"}


def test_ttl_is_about_five_minutes(api_client):
    request_otp(api_client)
    ttl = get_redis().ttl(f"otp:code:{blind_index(PHONE)}")
    assert 295 <= ttl <= 300


def test_ttl_follows_setting(api_client, settings):
    settings.OTP_TTL_SECONDS = 120
    request_otp(api_client)
    assert 115 <= get_redis().ttl(f"otp:code:{blind_index(PHONE)}") <= 120


def test_redis_key_derives_from_fingerprint_without_plain_phone(api_client):
    request_otp(api_client, "622 12 34 56")
    keys = get_redis().keys("*")
    assert keys
    for key in keys:
        assert "622123456" not in key
        assert "622 12 34 56" not in key
    assert any(KEY_PATTERN.match(key) for key in keys)
    assert f"otp:code:{blind_index(PHONE)}" in keys


def test_new_request_replaces_previous_code_and_resets_attempts(api_client, sms_outbox):
    request_otp(api_client)
    first = _stored()
    get_redis().hset(f"otp:code:{blind_index(PHONE)}", "attempts", 2)  # simule BE-012
    request_otp(api_client)
    second = _stored()
    assert first["hash"] != second["hash"]
    assert second["attempts"] == "0"
    assert second["hash"] == expected_hash(PHONE, code_in(sms_outbox[1].message))
    assert len(get_redis().keys("otp:code:*")) == 1


def test_quota_keys_do_not_contain_phone_or_ip_in_clear(api_client):
    request_otp(api_client, PHONE, ip="10.123.45.67")
    for key in get_redis().keys("*"):
        assert "10.123.45.67" not in key
        assert "622123456" not in key


def test_no_redis_content_contains_the_plain_code(api_client, sms_outbox):
    request_otp(api_client)
    code = code_in(sms_outbox[0].message)
    assert code not in all_redis_content()


def test_otp_hash_key_is_distinct_from_other_keys():
    assert django_settings.OTP_HASH_KEY != django_settings.BLIND_INDEX_KEY
    assert len(django_settings.OTP_HASH_KEY) >= 32
