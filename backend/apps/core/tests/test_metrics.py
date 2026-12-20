"""Métriques Prometheus et restriction d'accès à /metrics (BE-007)."""

import re
import runpy

import pytest

METRICS_URL = "/metrics"


def _metrics(api_client) -> str:
    response = api_client.get(METRICS_URL)
    assert response.status_code == 200
    return response.content.decode()


def test_metrics_exposes_http_request_counters(api_client):
    api_client.get("/health/live/")
    body = _metrics(api_client)
    assert "django_http_requests_total_by_method_total" in body
    assert 'django_http_responses_total_by_status_total{status="200"}' in body


def test_metrics_counter_increases_with_requests(api_client):
    def value() -> float:
        for line in _metrics(api_client).splitlines():
            if line.startswith('django_http_requests_total_by_method_total{method="GET"}'):
                return float(line.rsplit(" ", 1)[1])
        return 0.0

    before = value()
    api_client.get("/health/live/")
    api_client.get("/health/live/")
    assert value() >= before + 2


def test_metrics_exposes_database_counters(api_client, db):
    api_client.get("/health/ready/")
    assert "django_db_execute_total" in _metrics(api_client)


def test_metrics_content_type_is_prometheus_text(api_client):
    assert api_client.get(METRICS_URL)["Content-Type"].startswith("text/plain")


def test_metrics_denied_outside_allowed_networks(api_client, settings):
    settings.METRICS_ALLOWED_NETWORKS = ["10.0.0.0/8"]
    assert api_client.get(METRICS_URL, REMOTE_ADDR="203.0.113.9").status_code == 403
    assert api_client.get(METRICS_URL, REMOTE_ADDR="10.1.2.3").status_code == 200


def test_metrics_ignores_spoofed_forwarded_for(api_client, settings):
    settings.METRICS_ALLOWED_NETWORKS = ["10.0.0.0/8"]
    response = api_client.get(
        METRICS_URL, REMOTE_ADDR="203.0.113.9", HTTP_X_FORWARDED_FOR="10.1.2.3"
    )
    assert response.status_code == 403


def test_metrics_denied_response_leaks_nothing(api_client, settings):
    settings.METRICS_ALLOWED_NETWORKS = ["10.0.0.0/8"]
    body = api_client.get(METRICS_URL, REMOTE_ADDR="203.0.113.9").content.decode()
    assert "django_" not in body


def test_metrics_disabled_returns_404(api_client, settings):
    settings.METRICS_ENABLED = False
    assert api_client.get(METRICS_URL).status_code == 404


def test_metrics_invalid_network_config_denies(api_client, settings):
    settings.METRICS_ALLOWED_NETWORKS = ["not-a-network"]
    assert api_client.get(METRICS_URL).status_code == 403


def test_metrics_allows_ipv6_loopback(api_client, settings):
    settings.METRICS_ALLOWED_NETWORKS = ["::1/128"]
    assert api_client.get(METRICS_URL, REMOTE_ADDR="::1").status_code == 200


@pytest.fixture
def prod_settings(monkeypatch):
    monkeypatch.setenv("DJANGO_ALLOWED_HOSTS", "api.example.test")
    monkeypatch.delenv("METRICS_ALLOWED_NETWORKS", raising=False)
    monkeypatch.delenv("METRICS_ENABLED", raising=False)
    return runpy.run_module("config.settings.prod")


def test_prod_metrics_default_is_loopback_only(prod_settings):
    assert prod_settings["METRICS_ENABLED"] is True
    assert prod_settings["METRICS_ALLOWED_NETWORKS"] == ["127.0.0.1/32", "::1/128"]


def test_prod_network_list_comes_from_environment(monkeypatch):
    monkeypatch.setenv("DJANGO_ALLOWED_HOSTS", "api.example.test")
    monkeypatch.setenv("METRICS_ALLOWED_NETWORKS", "10.20.0.0/16, 192.168.5.0/24")
    conf = runpy.run_module("config.settings.prod")
    assert conf["METRICS_ALLOWED_NETWORKS"] == ["10.20.0.0/16", "192.168.5.0/24"]


def test_prod_ssl_redirect_exempts_probes_and_metrics(prod_settings):
    patterns = [re.compile(p) for p in prod_settings["SECURE_REDIRECT_EXEMPT"]]
    for path in ("health/live/", "health/ready/", "metrics"):
        assert any(p.match(path) for p in patterns), path
    assert not any(p.match("api/v1/ref/communes/") for p in patterns)


def test_prod_logging_is_json_with_redaction(prod_settings):
    console = prod_settings["LOGGING"]["handlers"]["console"]
    assert console["formatter"] == "json"
    assert "redact" in console["filters"]
