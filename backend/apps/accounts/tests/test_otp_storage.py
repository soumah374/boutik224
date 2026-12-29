"""Stockage Redis du code : HMAC seul, TTL, clé sans numéro, remplacement."""

import re

import pytest
from django.conf import settings as django_settings

from apps.core.redis_client import get_redis

from .otp_helpers import (
    OTHER_PHONE,
    PHONE,
    all_redis_content,
    code_in,
    expected_hash,
    request_otp,
    sms_key,
    sms_keys,
)

# Tout envoi de SMS écrit un SmsLog (BE-014) : accès base requis pour tout le module.
pytestmark = pytest.mark.django_db

KEY_PATTERN = re.compile(r"^otp:code:[0-9a-f]{64}:[0-9a-f]{64}$")


def _stored(phone=PHONE):
    return get_redis().hgetall(sms_key(phone))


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
    ttl = get_redis().ttl(sms_key())
    assert 295 <= ttl <= 300


def test_ttl_follows_setting(api_client, settings):
    settings.OTP_TTL_SECONDS = 120
    request_otp(api_client)
    assert 115 <= get_redis().ttl(sms_key()) <= 120


def test_redis_key_derives_from_fingerprint_without_plain_phone(api_client):
    request_otp(api_client, "622 12 34 56")
    keys = get_redis().keys("*")
    assert keys
    for key in keys:
        assert "622123456" not in key
        assert "622 12 34 56" not in key
    assert any(KEY_PATTERN.match(key) for key in keys)
    assert sms_key() in keys


def test_new_request_keeps_the_previous_code_and_its_attempts(api_client, sms_outbox):
    """BE-012-b : chaque demande a son entrée ; en redemander un n'en remplace aucune."""
    first_id = request_otp(api_client).json()["challenge_id"]
    get_redis().hset(sms_key(PHONE, first_id), "attempts", 2)
    second_id = request_otp(api_client).json()["challenge_id"]
    first = get_redis().hgetall(sms_key(PHONE, first_id))
    second = get_redis().hgetall(sms_key(PHONE, second_id))
    assert (first["attempts"], second["attempts"]) == ("2", "0")
    assert first["hash"] == expected_hash(PHONE, code_in(sms_outbox[0].message))
    assert second["hash"] == expected_hash(PHONE, code_in(sms_outbox[1].message))
    assert len(sms_keys()) == 2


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
