"""BE-011-b / m3 : le jeton chiffré du message d'envoi ne survit pas à la vie du code.

Le message Celery expire (`expires`), mais un message resté en file (le broker n'a pas de TTL de
file) garderait le jeton Fernet indéfiniment : le TTL est donc aussi porté par le message côté
broker (`expiration`) et vérifié par la tâche (`decrypt(token, ttl=...)`).
"""

import json
import logging
from unittest import mock

import kombu
import pytest
from freezegun import freeze_time

from apps.accounts import otp, services, tasks
from apps.accounts.tests.otp_helpers import PHONE, request_otp
from apps.core.crypto import blind_index, encrypt
from config.celery import app

pytestmark = pytest.mark.django_db

DELIVERY = "0b6f3c1e-8a52-4d0a-9c1b-2f7e5a4d9c11"


def _token() -> str:
    return encrypt(json.dumps({"p": PHONE, "c": "123456", "r": "demande-de-test"}))


@pytest.fixture
def real_publish():
    """Fait passer `apply_async` par le producteur kombu (broker en mémoire), hors mode eager."""
    app.conf.update(task_always_eager=False, broker_url="memory://")
    yield
    app.conf.update(task_always_eager=True)


def test_token_older_than_the_otp_ttl_is_not_delivered(settings, sms_outbox):
    settings.OTP_TTL_SECONDS = 300
    with freeze_time("2026-03-01 10:00:00") as clock:
        token = _token()
        clock.tick(301)
        otp.store_sms_code(
            blind_index(PHONE), "demande-de-test", "123456"
        )  # le code est valide : seul le jeton est vieux
        outcome = services.deliver_otp_sms(DELIVERY, token)
    assert outcome is services.OtpSmsOutcome.STALE
    assert sms_outbox == []


def test_token_within_the_otp_ttl_is_delivered(settings, sms_outbox):
    settings.OTP_TTL_SECONDS = 300
    with freeze_time("2026-03-01 10:00:00") as clock:
        token = _token()
        otp.store_sms_code(blind_index(PHONE), "demande-de-test", "123456")
        clock.tick(299)
        outcome = services.deliver_otp_sms(DELIVERY, token)
    assert outcome is services.OtpSmsOutcome.SENT
    assert len(sms_outbox) == 1


def test_ttl_follows_the_setting(settings, sms_outbox):
    settings.OTP_TTL_SECONDS = 60
    with freeze_time("2026-03-01 10:00:00") as clock:
        token = _token()
        clock.tick(61)
        otp.store_sms_code(blind_index(PHONE), "demande-de-test", "123456")
        assert services.deliver_otp_sms(DELIVERY, token) is services.OtpSmsOutcome.STALE


def test_expired_token_through_the_task_is_a_quiet_stale_not_an_error(settings, sms_outbox, caplog):
    caplog.set_level(logging.DEBUG)
    settings.OTP_TTL_SECONDS = 300
    with freeze_time("2026-03-01 10:00:00") as clock:
        token = _token()
        clock.tick(400)
        otp.store_sms_code(blind_index(PHONE), "demande-de-test", "123456")
        result = tasks.send_otp_sms.apply(args=[DELIVERY, token])
    assert result.successful()
    assert result.result == "stale"
    assert "otp_sms_invalid_message" not in caplog.text
    assert sms_outbox == []


def test_tampered_token_is_still_invalid_not_stale(sms_outbox):
    result = tasks.send_otp_sms.apply(args=[DELIVERY, "n'importe quoi"])
    assert result.result == "invalid"


def test_message_carries_a_broker_side_ttl(api_client, settings, real_publish):
    """`expiration` atteint réellement le broker (propriété du message AMQP, en secondes ici)."""
    settings.OTP_TTL_SECONDS = 120
    with mock.patch.object(kombu.Producer, "publish") as publish:
        assert request_otp(api_client).status_code == 202
    sent = publish.call_args.kwargs
    assert sent.get("expiration") == 120
    assert sent["headers"]["expires"] is not None


def test_expiration_follows_the_otp_ttl_setting(api_client, settings, real_publish):
    settings.OTP_TTL_SECONDS = 45
    with mock.patch.object(kombu.Producer, "publish") as publish:
        request_otp(api_client)
    assert publish.call_args.kwargs.get("expiration") == 45
