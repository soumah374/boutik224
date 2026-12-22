"""POST /auth/otp/ quand aucun fournisseur SMS n'est configuré (BE-014-b)."""

import logging

import pytest

from apps.accounts import services
from apps.core.models import SmsLog

from .admin_otp_helpers import REASON, make_issuer
from .factories import UserFactory
from .otp_helpers import PHONE, comparable_headers, request_otp, stored_entry, verify_otp

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def no_provider(settings):
    settings.SMS_PROVIDERS = []


def test_answers_503_identically_with_and_without_account(api_client):
    UserFactory(phone=PHONE)

    existing = request_otp(api_client, PHONE, ip="10.0.0.1")
    unknown = request_otp(api_client, "622 00 00 01", ip="10.0.0.2")

    assert existing.status_code == unknown.status_code == 503
    assert existing.json() == unknown.json()
    assert existing.json()["code"] == "otp_unavailable"
    assert comparable_headers(existing) == comparable_headers(unknown)


def test_no_code_is_generated_stored_or_logged(api_client, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    monkeypatch.setattr(
        "apps.accounts.otp.generate_code", lambda: pytest.fail("aucun code attendu")
    )

    assert request_otp(api_client).status_code == 503

    assert stored_entry() == {}
    assert not SmsLog.objects.exists()
    assert any(r.message == "otp_sms_not_configured" for r in caplog.records)
    assert "622123456" not in "".join(str(r.__dict__) for r in caplog.records)


def test_a_request_does_not_cancel_an_admin_code(api_client):
    issued = services.issue_admin_otp(make_issuer(), PHONE, REASON)

    for _ in range(5):
        assert request_otp(api_client).status_code == 503  # jamais 429 : quota non consommé

    assert verify_otp(api_client, issued.code).status_code == 200


def test_invalid_numbers_and_ip_quota_still_apply(api_client, settings):
    settings.OTP_IP_LIMIT = 2

    assert request_otp(api_client, "12").status_code == 400
    assert request_otp(api_client).status_code == 503
    assert request_otp(api_client).status_code == 429
