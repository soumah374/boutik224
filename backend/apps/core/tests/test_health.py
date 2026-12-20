from unittest import mock

import pytest

HEALTH_URL = "/api/v1/health/"


@pytest.mark.django_db
def test_health_ok_when_database_and_redis_are_up(api_client):
    response = api_client.get(HEALTH_URL)
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "checks": {"database": "ok", "redis": "ok"}}


def test_health_is_public_and_needs_no_authentication(api_client, db):
    assert api_client.get(HEALTH_URL).status_code == 200


def test_health_503_when_redis_is_down(api_client, db):
    broken = mock.Mock()
    broken.set.side_effect = ConnectionError("redis down")
    with mock.patch("apps.core.services.cache", broken):
        response = api_client.get(HEALTH_URL)
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["checks"] == {"database": "ok", "redis": "error"}
    assert "redis down" not in response.content.decode()


def test_health_503_when_database_is_down(api_client, db):
    broken = mock.MagicMock()
    broken.cursor.side_effect = RuntimeError("db down")
    with mock.patch("apps.core.services.connection", broken):
        response = api_client.get(HEALTH_URL)
    assert response.status_code == 503
    assert response.json()["checks"]["database"] == "error"
    assert response.json()["checks"]["redis"] == "ok"
