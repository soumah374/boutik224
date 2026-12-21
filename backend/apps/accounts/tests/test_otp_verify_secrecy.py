"""Ni code, ni numéro, ni jeton dans les logs ; aucun jeton hors de la réponse."""

import logging
from unittest import mock

import pytest
import redis

from apps.accounts.models import Device

from .otp_helpers import DEVICE, all_redis_content, issue_code, verify_otp, wrong_code

pytestmark = pytest.mark.django_db

PHONE_FORMS = ["622123456", "622 12 34 56", "+224622123456", "224622123456"]


def _logged(caplog) -> str:
    chunks = []
    for record in caplog.records:
        chunks += [record.getMessage(), str(record.__dict__), record.exc_text or ""]
    return "\n".join(chunks)


def test_nothing_sensitive_is_logged_on_any_path(api_client, sms_outbox, caplog, settings):
    caplog.set_level(logging.DEBUG)
    settings.VERIFY_IP_LIMIT = 6
    code = issue_code(api_client, sms_outbox)
    wrong = wrong_code(code)
    verify_otp(api_client, wrong)  # échec
    verify_otp(api_client, "abc")  # 400
    ok = verify_otp(api_client, code).json()  # succès
    verify_otp(api_client, code)  # réutilisation
    for _ in range(3):
        verify_otp(api_client, wrong)  # jusqu'au 429
    broken = mock.Mock()
    broken.pipeline.side_effect = redis.ConnectionError("down")
    with mock.patch("apps.accounts.otp.get_redis", return_value=broken):
        verify_otp(api_client, code, ip="10.5.5.5")  # 503
    logged = _logged(caplog)
    assert any(r.name == "boutik224.access" for r in caplog.records)
    assert code not in logged
    assert wrong not in logged
    assert ok["access"] not in logged
    assert ok["refresh"] not in logged
    assert DEVICE not in logged
    for form in PHONE_FORMS:
        assert form not in logged


def test_tokens_and_code_are_not_stored_in_redis(api_client, sms_outbox):
    code = issue_code(api_client, sms_outbox)
    body = verify_otp(api_client, code).json()
    content = all_redis_content()
    assert body["access"] not in content
    assert body["refresh"] not in content
    assert code not in content


def test_database_stores_only_the_refresh_jti_not_the_token(api_client, sms_outbox):
    body = verify_otp(api_client, issue_code(api_client, sms_outbox)).json()
    device = Device.objects.get()
    assert device.refresh_jti
    assert device.refresh_jti not in (body["access"], body["refresh"])
    assert len(device.refresh_jti) <= 64
