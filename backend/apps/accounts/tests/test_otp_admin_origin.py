"""Origine d'un code OTP (BE-014-b) et suppression limitée à son propre code."""

from unittest import mock

import pytest
import redis

from apps.accounts import otp
from apps.core.crypto import blind_index
from apps.core.redis_client import get_redis
from apps.core.sms import SmsDeliveryError

from .otp_helpers import PHONE, request_otp

PHONE_HASH = "a" * 64


def test_admin_issued_code_is_reported_as_such():
    otp.store_code(PHONE_HASH, "123456", admin_issued=True)

    proof = otp.consume(PHONE_HASH, "123456")

    assert proof.matched is True
    assert proof.admin_issued is True


def test_default_code_is_not_admin_issued():
    otp.store_code(PHONE_HASH, "123456")

    proof = otp.consume(PHONE_HASH, "123456")

    assert (proof.matched, proof.admin_issued) == (True, False)


def test_a_new_code_clears_the_admin_origin():
    otp.store_code(PHONE_HASH, "123456", admin_issued=True)
    otp.store_code(PHONE_HASH, "654321")

    assert otp.consume(PHONE_HASH, "654321").admin_issued is False


def test_wrong_code_is_not_matched():
    otp.store_code(PHONE_HASH, "123456", admin_issued=True)

    assert otp.consume(PHONE_HASH, "000000").matched is False


def test_discard_with_a_code_removes_only_that_code():
    otp.store_code(PHONE_HASH, "654321")

    otp.discard_code(PHONE_HASH, "123456")
    assert get_redis().exists(otp.code_key(PHONE_HASH)) == 1

    otp.discard_code(PHONE_HASH, "654321")
    assert get_redis().exists(otp.code_key(PHONE_HASH)) == 0


@pytest.mark.django_db  # tout envoi écrit un SmsLog
def test_failed_sms_does_not_delete_a_code_generated_meanwhile(api_client, monkeypatch):
    """Un code émis depuis l'admin pendant l'envoi (lent) survit à l'échec de cet envoi."""
    phone_hash = blind_index(PHONE)

    class SlowThenFailing:
        def send(self, to, message, *, purpose):
            otp.store_code(phone_hash, "424242", admin_issued=True)
            raise SmsDeliveryError("x")

    monkeypatch.setattr("apps.core.sms_service.get_sms_provider", lambda: SlowThenFailing())
    # Le code tiré par la demande SMS diffère du code admin.
    monkeypatch.setattr("apps.accounts.otp.generate_code", lambda: "111111")

    # Envoi en arrière-plan (BE-011-a) : la demande est acceptée, l'échec survient dans le worker.
    assert request_otp(api_client).status_code == 202
    assert otp.consume(phone_hash, "424242").matched is True


def test_endless_contention_on_discard_raises_redis_error():
    client = mock.MagicMock()
    pipe = client.pipeline.return_value.__enter__.return_value
    pipe.hget.return_value = otp.code_hash(PHONE_HASH, "123456")
    pipe.execute.side_effect = redis.WatchError()
    with (
        mock.patch("apps.accounts.otp.get_redis", return_value=client),
        pytest.raises(redis.RedisError),
    ):
        otp.discard_code(PHONE_HASH, "123456")
    assert pipe.execute.call_count == otp.MAX_WATCH_RETRIES
