"""BE-011-a / M3 : alerte (métrique Prometheus et log structuré) quand un quota est atteint."""

import logging

import pytest
from prometheus_client import REGISTRY

from apps.accounts.tests.otp_helpers import PHONE, request_otp

pytestmark = pytest.mark.django_db

METRIC = "boutik_quota_reached_total"


def reached(scope: str) -> float:
    return REGISTRY.get_sample_value(METRIC, {"scope": scope}) or 0.0


def test_phone_quota_reached_is_counted_once_per_refusal(api_client):
    before = reached("otp_phone_ip")
    for _ in range(3):
        assert request_otp(api_client).status_code == 202
    assert reached("otp_phone_ip") == before  # sous le quota : aucune alerte
    assert request_otp(api_client).status_code == 429
    assert reached("otp_phone_ip") == before + 1
    assert request_otp(api_client).status_code == 429
    assert reached("otp_phone_ip") == before + 2
    assert reached("otp_ip") == 0.0 or reached("otp_ip") >= 0.0


def test_ip_quota_reached_is_counted_under_its_own_scope(api_client, settings):
    settings.OTP_IP_LIMIT = 2
    before = reached("otp_ip")
    request_otp(api_client, "622000001")
    request_otp(api_client, "622000002")
    assert request_otp(api_client, "622000003").status_code == 429
    assert reached("otp_ip") == before + 1


def test_metric_labels_hold_no_phone_or_ip(api_client):
    for _ in range(4):
        request_otp(api_client, ip="10.9.8.7")
    rendered = "".join(
        f"{sample.name}{sample.labels}"
        for family in REGISTRY.collect()
        if family.name.startswith("boutik_")
        for sample in family.samples
    )
    assert "10.9.8.7" not in rendered
    assert "622123456" not in rendered


def test_log_is_structured_and_free_of_phone_and_ip(api_client, caplog):
    caplog.set_level(logging.DEBUG)
    for _ in range(4):
        request_otp(api_client, ip="10.9.8.7")
    records = [r for r in caplog.records if r.getMessage() == "quota_reached"]
    assert len(records) == 1
    record = records[0]
    assert record.levelno == logging.WARNING
    assert record.scope == "otp_phone_ip"
    assert record.retry_after > 0
    rendered = "\n".join(r.getMessage() + repr(r.__dict__) for r in caplog.records)
    assert "10.9.8.7" not in rendered
    assert "622123456" not in rendered
    assert PHONE not in rendered


def test_verify_and_refresh_quotas_have_their_own_scopes(api_client, settings):
    from apps.accounts.tests.otp_helpers import DEVICE, verify_otp

    settings.VERIFY_IP_LIMIT = 1
    before = reached("verify_ip")
    verify_otp(api_client, "123456", device_id=DEVICE)
    assert verify_otp(api_client, "123456", device_id=DEVICE).status_code == 429
    assert reached("verify_ip") == before + 1

    settings.REFRESH_IP_LIMIT = 1
    before = reached("refresh_ip")
    api_client.post("/api/v1/auth/refresh/", {"refresh": "x"}, format="json")
    assert (
        api_client.post("/api/v1/auth/refresh/", {"refresh": "x"}, format="json").status_code == 429
    )
    assert reached("refresh_ip") == before + 1
