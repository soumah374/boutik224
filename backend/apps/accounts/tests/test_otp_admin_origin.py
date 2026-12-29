"""Codes SMS et code de l'équipe : entrées séparées, suppression limitée à sa propre demande."""

import pytest

from apps.accounts import otp
from apps.core.crypto import blind_index
from apps.core.redis_client import get_redis
from apps.core.sms import SmsDeliveryError

from .otp_helpers import PHONE, request_otp

PHONE_HASH = "a" * 64
SOURCE = "10.0.0.1"


def test_a_team_code_is_not_an_sms_code():
    otp.store_team_code(PHONE_HASH, "123456")

    assert otp.consume_sms_code(PHONE_HASH, "demande", "123456") is False
    assert otp.consume_team_code(PHONE_HASH, "123456", SOURCE) is True


def test_an_sms_code_is_not_a_team_code():
    otp.store_sms_code(PHONE_HASH, "demande", "123456")

    assert otp.consume_team_code(PHONE_HASH, "123456", SOURCE) is False
    assert otp.consume_sms_code(PHONE_HASH, "demande", "123456") is True


def test_discard_removes_only_that_request():
    otp.store_sms_code(PHONE_HASH, "premiere", "111111")
    otp.store_sms_code(PHONE_HASH, "seconde", "222222")
    otp.store_team_code(PHONE_HASH, "333333")

    otp.discard_sms_code(PHONE_HASH, "premiere")

    assert otp.is_pending(PHONE_HASH, "premiere") is False
    assert otp.is_pending(PHONE_HASH, "seconde") is True
    assert otp.has_team_code(PHONE_HASH) is True


@pytest.mark.django_db  # tout envoi écrit un SmsLog
def test_failed_sms_does_not_delete_a_code_generated_meanwhile(api_client, monkeypatch):
    """Un code émis depuis l'admin pendant l'envoi (lent) survit à l'échec de cet envoi."""
    phone_hash = blind_index(PHONE)

    class SlowThenFailing:
        def send(self, to, message, *, purpose):
            otp.store_team_code(phone_hash, "424242")
            raise SmsDeliveryError("x")

    monkeypatch.setattr("apps.core.sms_service.get_sms_provider", lambda: SlowThenFailing())
    # Le code tiré par la demande SMS diffère du code admin.
    monkeypatch.setattr("apps.accounts.otp.generate_code", lambda: "111111")

    # Envoi en arrière-plan (BE-011-a) : la demande est acceptée, l'échec survient dans le worker.
    assert request_otp(api_client).status_code == 202
    assert get_redis().keys("otp:code:*") == []
    assert otp.consume_team_code(phone_hash, "424242", SOURCE) is True
