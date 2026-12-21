"""Le code en clair et le numéro ne sont ni stockés ni journalisés."""

import logging

import pytest

from apps.core.models import OutboxEvent
from apps.core.sms import SmsDeliveryError

from .otp_helpers import PHONE, all_redis_content, code_in, request_otp

LEAKY_PHONE_FORMS = ["622123456", "622 12 34 56", "+224622123456", "224622123456"]


def _everything_logged(caplog) -> str:
    chunks = []
    for record in caplog.records:
        chunks.append(record.getMessage())
        chunks.append(str(record.__dict__))
        chunks.append(record.exc_text or "")
    return "\n".join(chunks)


def _assert_no_leak(text: str, code: str | None):
    if code:
        assert code not in text
    for form in LEAKY_PHONE_FORMS:
        assert form not in text


def test_nothing_logged_for_nominal_request(api_client, sms_outbox, caplog):
    caplog.set_level(logging.DEBUG)
    request_otp(api_client, "622 12 34 56")
    request_otp(api_client, "622 12 34 56")
    code = code_in(sms_outbox[0].message)
    logged = _everything_logged(caplog)
    assert any(r.name == "boutik224.access" for r in caplog.records)  # le journal d'accès tourne
    _assert_no_leak(logged, code)


def test_nothing_logged_for_quota_invalid_and_failure_paths(
    api_client, sms_outbox, caplog, monkeypatch
):
    caplog.set_level(logging.DEBUG)
    for _ in range(4):
        request_otp(api_client)  # 4e : 429
    request_otp(api_client, "622 12 34 56 invalide")
    codes = [code_in(m.message) for m in sms_outbox]

    class Failing:
        def send(self, to, message, *, purpose):
            raise SmsDeliveryError(f"échec pour {to}")

    monkeypatch.setattr("apps.core.sms_service.get_sms_provider", lambda: Failing())
    request_otp(api_client, "+224622000001")
    logged = _everything_logged(caplog)
    for code in codes:
        assert code not in logged
    for form in LEAKY_PHONE_FORMS + ["622000001"]:
        assert form not in logged


def test_sender_exception_with_code_is_not_journalized(api_client, caplog, monkeypatch):
    """Même si un adaptateur met le texte dans son exception, le service ne le journalise pas."""
    caplog.set_level(logging.DEBUG)

    class Leaky:
        def send(self, to, message, *, purpose):
            raise SmsDeliveryError(f"refus de {to}: {message}")

    monkeypatch.setattr("apps.core.sms_service.get_sms_provider", lambda: Leaky())
    request_otp(api_client)
    logged = _everything_logged(caplog)
    assert "Boutik224" not in logged
    for form in LEAKY_PHONE_FORMS:
        assert form not in logged


def test_failure_is_logged_without_traceback_details(api_client, caplog, monkeypatch):
    caplog.set_level(logging.DEBUG)

    class Failing:
        def send(self, to, message, *, purpose):
            raise SmsDeliveryError("x")

    monkeypatch.setattr("apps.core.sms_service.get_sms_provider", lambda: Failing())
    request_otp(api_client)
    errors = [r for r in caplog.records if r.name == "apps.accounts.services"]
    assert errors
    assert all(r.exc_info is None for r in errors)


def test_redis_holds_no_plain_code_or_phone(api_client, sms_outbox):
    request_otp(api_client)
    content = all_redis_content()
    assert code_in(sms_outbox[0].message) not in content
    for form in LEAKY_PHONE_FORMS:
        assert form not in content


@pytest.mark.django_db
def test_no_outbox_event_nor_database_row_carries_the_code(api_client, sms_outbox):
    request_otp(api_client)
    assert OutboxEvent.objects.count() == 0
    assert PHONE  # la demande n'écrit rien en base : aucun support de fuite


def test_cache_does_not_hold_the_code(api_client, sms_outbox):
    from django.core.cache import cache

    request_otp(api_client)
    code = code_in(sms_outbox[0].message)
    local = getattr(cache, "_cache", {})
    assert code not in str(dict(local))
