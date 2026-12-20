"""Sondes /health/live/ et /health/ready/ (BE-007)."""

import time
from unittest import mock

import pytest

LIVE_URL = "/health/live/"
READY_URL = "/health/ready/"
LEGACY_URL = "/api/v1/health/"


@pytest.fixture
def memory_broker(settings):
    """Courtier kombu en mémoire : vrai code kombu, aucun réseau."""
    settings.CELERY_BROKER_URL = "memory://"


def _broken_connection():
    broken = mock.MagicMock()
    broken.cursor.side_effect = RuntimeError("postgres://user:s3cret@db/boutik down")
    return broken


def test_live_is_200_without_any_dependency(api_client):
    with (
        mock.patch("apps.core.services.connection", _broken_connection()),
        mock.patch("apps.core.services.cache", mock.Mock(**{"set.side_effect": OSError})),
        mock.patch("apps.core.services.Connection", side_effect=OSError("broker down")),
    ):
        response = api_client.get(LIVE_URL)
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_live_is_public(api_client):
    response = api_client.get(LIVE_URL, HTTP_AUTHORIZATION="Bearer not-a-valid-token")
    assert response.status_code == 200


def test_ready_200_when_everything_is_up(api_client, db, memory_broker):
    response = api_client.get(READY_URL)
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "checks": {"database": "ok", "redis": "ok", "broker": "ok"},
    }


def test_ready_503_when_database_is_down(api_client, db, memory_broker):
    with mock.patch("apps.core.services.connection", _broken_connection()):
        response = api_client.get(READY_URL)
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["checks"] == {"database": "error", "redis": "ok", "broker": "ok"}
    assert "s3cret" not in response.content.decode()


def test_ready_503_when_redis_is_down(api_client, db, memory_broker):
    broken = mock.Mock()
    broken.set.side_effect = ConnectionError("redis://:pwd@redis:6379/0 down")
    with mock.patch("apps.core.services.cache", broken):
        response = api_client.get(READY_URL)
    assert response.status_code == 503
    assert response.json()["checks"] == {"database": "ok", "redis": "error", "broker": "ok"}
    assert "pwd" not in response.content.decode()


def test_ready_503_when_broker_is_down(api_client, db, caplog):
    with mock.patch(
        "apps.core.services.Connection", side_effect=OSError("amqp://user:brokerpw@mq:5672//")
    ):
        response = api_client.get(READY_URL)
    assert response.status_code == 503
    assert response.json()["checks"] == {"database": "ok", "redis": "ok", "broker": "error"}
    assert "brokerpw" not in response.content.decode()
    assert "brokerpw" not in caplog.text


def test_ready_reports_unreachable_real_broker_as_error(api_client, db, settings):
    settings.CELERY_BROKER_URL = "redis://127.0.0.1:1/0"  # port fermé : refus immédiat
    response = api_client.get(READY_URL)
    assert response.status_code == 503
    assert response.json()["checks"]["broker"] == "error"


def test_ready_check_times_out_instead_of_hanging(api_client, db, memory_broker, settings):
    settings.HEALTH_CHECK_TIMEOUT = 0.2
    slow = mock.MagicMock()

    def hang(*args, **kwargs):
        time.sleep(0.6)
        raise RuntimeError("trop tard")

    slow.cursor.side_effect = hang
    start = time.monotonic()
    with mock.patch("apps.core.services.connection", slow):
        response = api_client.get(READY_URL)
    assert time.monotonic() - start < 0.5
    assert response.status_code == 503
    assert response.json()["checks"]["database"] == "error"
    time.sleep(0.6)  # laisse le thread du faux contrôle se terminer avant la fin du test


def test_ready_is_not_cacheable(api_client, db, memory_broker):
    assert api_client.get(READY_URL)["Cache-Control"] == "no-store"


def test_legacy_endpoint_is_kept_unchanged(api_client, db):
    response = api_client.get(LEGACY_URL)
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "checks": {"database": "ok", "redis": "ok"}}


def test_legacy_endpoint_is_deprecated_and_probes_are_not_in_public_schema():
    from drf_spectacular.generators import SchemaGenerator

    schema = SchemaGenerator().get_schema(request=None, public=True)
    assert schema["paths"]["/api/v1/health/"]["get"].get("deprecated") is True
    assert "/health/live/" not in schema["paths"]
    assert "/health/ready/" not in schema["paths"]


def test_adding_root_probes_does_not_change_the_openapi_tag_of_health_endpoint():
    from drf_spectacular.generators import SchemaGenerator

    schema = SchemaGenerator().get_schema(request=None, public=True)
    assert schema["paths"]["/api/v1/health/"]["get"]["tags"] == ["health"]
