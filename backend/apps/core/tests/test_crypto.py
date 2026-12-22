import re

import pytest
from cryptography.fernet import Fernet
from django.core.exceptions import ImproperlyConfigured
from django.test import override_settings

from apps.core import crypto

KEY_A = "gxrjb9tbgwqnNhy8kCfmxc9STGsi84WN-0eg3bPWwBw="
KEY_B = "_BMkkraqkeVeVP3U1b4l2qjJwX5ZWaadcj_ti5VJbKM="
KEY_C = "7gGZNJuZZpnEMOeFLIeWLi3p6KqoZ7pwkP4aij7aKfw="


def test_encrypt_round_trip():
    token = crypto.encrypt("+224622123456")
    assert "622123456" not in token
    assert crypto.decrypt(token) == "+224622123456"


def test_two_encryptions_differ_but_decrypt_identically():
    first, second = crypto.encrypt("+224622123456"), crypto.encrypt("+224622123456")
    assert first != second
    assert crypto.decrypt(first) == crypto.decrypt(second) == "+224622123456"


def test_ciphertext_is_authenticated():
    token = crypto.encrypt("+224622123456")
    tampered = token[:-4] + ("AAAA" if not token.endswith("AAAA") else "BBBB")
    with pytest.raises(crypto.DecryptionError):
        crypto.decrypt(tampered)


def test_decrypt_garbage_raises_domain_error():
    with pytest.raises(crypto.DecryptionError):
        crypto.decrypt("pas-un-jeton")


def test_blind_index_is_deterministic_hex_sha256_sized():
    first = crypto.blind_index("+224622123456")
    assert first == crypto.blind_index("+224622123456")
    assert re.fullmatch(r"[0-9a-f]{64}", first)
    assert "622123456" not in first
    assert first != crypto.blind_index("+224622123457")


def test_blind_index_depends_on_its_own_key_not_the_encryption_key():
    baseline = crypto.blind_index("+224622123456")
    with override_settings(BLIND_INDEX_KEY="another-blind-index-key-0123456789abcdef"):
        assert crypto.blind_index("+224622123456") != baseline
    with override_settings(FIELD_ENCRYPTION_KEYS=[KEY_C]):
        assert crypto.blind_index("+224622123456") == baseline


def test_rotation_old_tokens_remain_readable_after_new_primary_key():
    with override_settings(FIELD_ENCRYPTION_KEYS=[KEY_A]):
        old_token = crypto.encrypt("+224622123456")
    with override_settings(FIELD_ENCRYPTION_KEYS=[KEY_B, KEY_A]):
        assert crypto.decrypt(old_token) == "+224622123456"
        new_token = crypto.encrypt("+224622123456")
        assert Fernet(KEY_B).decrypt(new_token.encode()) == b"+224622123456"
    with override_settings(FIELD_ENCRYPTION_KEYS=[KEY_B]), pytest.raises(crypto.DecryptionError):
        crypto.decrypt(old_token)


def test_reencrypt_moves_token_to_primary_key():
    with override_settings(FIELD_ENCRYPTION_KEYS=[KEY_A]):
        old_token = crypto.encrypt("+224622123456")
    with override_settings(FIELD_ENCRYPTION_KEYS=[KEY_B, KEY_A]):
        rotated = crypto.reencrypt(old_token)
    with override_settings(FIELD_ENCRYPTION_KEYS=[KEY_B]):
        assert crypto.decrypt(rotated) == "+224622123456"


@pytest.mark.parametrize(
    "keys,blind",
    [
        ([], "x" * 40),
        (["not-a-fernet-key"], "x" * 40),
        ([KEY_A], ""),
        ([KEY_A], "trop-court"),
    ],
)
def test_check_configuration_rejects_bad_settings(keys, blind):
    with (
        override_settings(FIELD_ENCRYPTION_KEYS=keys, BLIND_INDEX_KEY=blind),
        pytest.raises(ImproperlyConfigured),
    ):
        crypto.check_configuration()


def test_check_configuration_accepts_test_settings():
    crypto.check_configuration()


# ------------------------------------------------------------------ BE-011-b : TTL du jeton


def test_decrypt_with_ttl_accepts_a_fresh_token():
    from freezegun import freeze_time

    with freeze_time("2026-03-01 10:00:00") as clock:
        token = crypto.encrypt("secret")
        clock.tick(59)
        assert crypto.decrypt(token, ttl=60) == "secret"


def test_decrypt_with_ttl_rejects_an_old_token_with_a_specific_error():
    from freezegun import freeze_time

    with freeze_time("2026-03-01 10:00:00") as clock:
        token = crypto.encrypt("secret")
        clock.tick(61)
        with pytest.raises(crypto.TokenExpiredError):
            crypto.decrypt(token, ttl=60)
        assert crypto.decrypt(token) == "secret"  # sans ttl : toujours lisible


def test_expired_token_error_is_a_decryption_error():
    assert issubclass(crypto.TokenExpiredError, crypto.DecryptionError)


def test_decrypt_with_ttl_reports_a_tampered_token_as_unreadable_not_expired():
    with pytest.raises(crypto.DecryptionError) as raised:
        crypto.decrypt("n'importe quoi", ttl=60)
    assert not isinstance(raised.value, crypto.TokenExpiredError)
