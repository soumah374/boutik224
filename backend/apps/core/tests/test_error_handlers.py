"""404 et 500 hors des vues DRF : JSON au format commun sous /api/ (BE-003-a, B-2)."""

import logging

import pytest
from django.test import Client, override_settings
from django.urls import path
from rest_framework.test import APIClient

from config.urls import handler400, handler404, handler500  # noqa: E402, F401

COMMON_KEYS = {"code", "message", "details"}


def _boom(request):
    raise RuntimeError("secret-internal-detail")


urlpatterns = [path("api/v1/boom/", _boom), path("boom/", _boom)]


@pytest.mark.parametrize("url", ["/api/v1/nope", "/api/v1/ref/zzz/", "/api/zzz/"])
def test_unknown_api_url_returns_common_json_404(url):
    response = APIClient().get(url)
    assert response.status_code == 404
    assert response["Content-Type"].startswith("application/json")
    body = response.json()
    assert set(body) == COMMON_KEYS
    assert body["code"] == "not_found"
    assert body["details"] == {}


def test_unknown_non_api_url_keeps_django_default_404():
    response = Client().get("/zzz/")
    assert response.status_code == 404
    assert "application/json" not in response["Content-Type"]


@override_settings(ROOT_URLCONF="apps.core.tests.test_error_handlers")
def test_unhandled_exception_returns_common_json_500_without_leak(caplog):
    client = Client(raise_request_exception=False)
    with caplog.at_level(logging.ERROR, logger="django.request"):
        response = client.get("/api/v1/boom/")
    assert response.status_code == 500
    assert response["Content-Type"].startswith("application/json")
    body = response.json()
    assert set(body) == COMMON_KEYS
    assert body["code"] == "server_error"
    assert "secret-internal-detail" not in response.content.decode()
    assert any(r.exc_info for r in caplog.records)  # trace conservée dans les logs


@override_settings(ROOT_URLCONF="apps.core.tests.test_error_handlers")
def test_non_api_500_is_not_json():
    response = Client(raise_request_exception=False).get("/boom/")
    assert response.status_code == 500
    assert "application/json" not in response["Content-Type"]


def test_disallowed_host_on_api_returns_common_json_400():
    response = Client().get("/api/v1/health/", HTTP_HOST="evil.example")
    assert response.status_code == 400
    assert response["Content-Type"].startswith("application/json")
    body = response.json()
    assert set(body) == COMMON_KEYS
    assert body["code"] == "bad_request"
    assert "evil.example" not in response.content.decode()


def test_disallowed_host_outside_api_keeps_django_default_400():
    response = Client().get("/zzz/", HTTP_HOST="evil.example")
    assert response.status_code == 400
    assert "application/json" not in response["Content-Type"]
