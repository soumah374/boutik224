"""Limitation de débit par défaut (BE-003-a, B-1) : anonyme par IP, authentifié par compte."""

import pytest
from rest_framework.test import APIClient

from apps.accounts.tests.session_helpers import DEVICES_URL, login

PUBLIC_URL = "/api/v1/ref/communes/"


@pytest.fixture
def low_limits(settings):
    settings.API_THROTTLE_ANON_PER_MINUTE = 3
    settings.API_THROTTLE_USER_PER_MINUTE = 5


def _get(client, url=PUBLIC_URL, ip="10.0.0.1", **extra):
    return client.get(url, REMOTE_ADDR=ip, **extra)


@pytest.mark.django_db
def test_anonymous_requests_are_limited_per_ip_with_common_error_format(low_limits):
    client = APIClient()
    assert [_get(client).status_code for _ in range(3)] == [200, 200, 200]
    blocked = _get(client)
    assert blocked.status_code == 429
    body = blocked.json()
    assert body["code"] == "rate_limited"
    assert set(body) == {"code", "message", "details"}
    assert 1 <= int(blocked["Retry-After"]) <= 60
    assert body["details"]["retry_after"] == int(blocked["Retry-After"])


@pytest.mark.django_db
def test_anonymous_limit_is_per_ip(low_limits):
    client = APIClient()
    for _ in range(4):
        _get(client, ip="10.0.0.1")
    assert _get(client, ip="10.0.0.2").status_code == 200


@pytest.mark.django_db
def test_x_forwarded_for_is_ignored_without_trusted_proxy(low_limits):
    client = APIClient()
    for i in range(3):
        _get(client, HTTP_X_FORWARDED_FOR=f"1.1.1.{i}")
    assert _get(client, HTTP_X_FORWARDED_FOR="9.9.9.9").status_code == 429


@pytest.mark.django_db
def test_x_forwarded_for_is_used_behind_trusted_proxy(low_limits, settings):
    settings.TRUSTED_PROXY_COUNT = 1
    client = APIClient()
    for _ in range(3):
        _get(client, HTTP_X_FORWARDED_FOR="1.1.1.1")
    assert _get(client, HTTP_X_FORWARDED_FOR="1.1.1.1").status_code == 429
    assert _get(client, HTTP_X_FORWARDED_FOR="2.2.2.2").status_code == 200


@pytest.mark.django_db
def test_authenticated_requests_are_limited_per_account_not_per_ip(low_limits, sms_outbox):
    client = APIClient()
    tokens = login(client, sms_outbox)
    auth = {"HTTP_AUTHORIZATION": f"Bearer {tokens['access']}"}
    # L'IP change à chaque appel : le quota suit le compte (5/min), pas l'adresse.
    codes = [_get(client, DEVICES_URL, ip=f"10.1.0.{i}", **auth).status_code for i in range(6)]
    assert codes[:5] == [200] * 5
    assert codes[5] == 429


@pytest.mark.django_db
def test_authenticated_quota_is_separate_from_anonymous_quota(low_limits, sms_outbox):
    client = APIClient()
    tokens = login(client, sms_outbox)
    for _ in range(4):
        _get(client)  # épuise le quota anonyme de l'IP
    auth = {"HTTP_AUTHORIZATION": f"Bearer {tokens['access']}"}
    assert _get(client, DEVICES_URL, **auth).status_code == 200


@pytest.mark.django_db
def test_window_resets_after_a_minute(low_limits):
    from apps.core.tests import fake_redis

    client = APIClient()
    for _ in range(4):
        _get(client)
    fake_redis.reset()  # équivaut à l'expiration de la fenêtre
    assert _get(client).status_code == 200


@pytest.mark.django_db
def test_health_probes_are_never_throttled(low_limits):
    client = APIClient()
    for _ in range(10):
        assert client.get("/health/live/", REMOTE_ADDR="10.0.0.1").status_code == 200


@pytest.mark.django_db
def test_redis_outage_does_not_take_the_api_down(low_limits, settings):
    settings.REDIS_CLIENT_FACTORY = "apps.core.tests.fake_redis.broken_factory"
    client = APIClient()
    assert [_get(client).status_code for _ in range(5)] == [200] * 5


@pytest.mark.django_db
def test_default_rates_are_generous_enough_for_normal_use(settings):
    assert settings.API_THROTTLE_ANON_PER_MINUTE >= 60
    assert settings.API_THROTTLE_USER_PER_MINUTE >= settings.API_THROTTLE_ANON_PER_MINUTE


def test_otp_endpoints_keep_their_own_quota_only():
    from apps.accounts.api.views import OtpRequestView, OtpVerifyView, RefreshView

    for view in (OtpRequestView, OtpVerifyView, RefreshView):
        assert view.throttle_classes == []
