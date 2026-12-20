"""Identifiant de requête : middleware, logs JSON, tâches Celery (BE-007)."""

import re
from types import SimpleNamespace

import pytest
from celery.signals import before_task_publish, task_postrun, task_prerun

from .log_helpers import console_capture, json_lines

HEADER = "X-Request-ID"
LIVE_URL = "/health/live/"


@pytest.fixture
def log_urls(settings):
    settings.ROOT_URLCONF = "apps.core.tests.urls_observability"


@pytest.fixture
def capture():
    logger, stream = console_capture("apps.core.tests.urls_observability")
    yield logger, stream
    logger.handlers = []


def test_request_id_is_generated_when_absent(api_client):
    response = api_client.get(LIVE_URL)
    assert re.fullmatch(r"[0-9a-f]{32}", response[HEADER])


def test_generated_ids_are_unique(api_client):
    assert api_client.get(LIVE_URL)[HEADER] != api_client.get(LIVE_URL)[HEADER]


def test_incoming_request_id_is_reused(api_client):
    response = api_client.get(LIVE_URL, HTTP_X_REQUEST_ID="front-abc_123.XYZ")
    assert response[HEADER] == "front-abc_123.XYZ"


@pytest.mark.parametrize(
    "bad",
    ["a" * 200, "id with spaces", "inj\x01ect", "<script>x</script>", "x;y", ""],
)
def test_invalid_incoming_request_id_is_replaced(api_client, bad):
    response = api_client.get(LIVE_URL, HTTP_X_REQUEST_ID=bad)
    assert response[HEADER] != bad
    assert re.fullmatch(r"[0-9a-f]{32}", response[HEADER])


def test_request_id_is_in_every_json_log_of_the_request(api_client, log_urls, capture):
    _, stream = capture
    response = api_client.get("/_test/log/", {"phone": "x"}, HTTP_X_REQUEST_ID="trace-0001")
    assert response[HEADER] == "trace-0001"
    lines = json_lines(stream)
    assert lines
    assert all(line["request_id"] == "trace-0001" for line in lines)
    assert {"level", "message", "name"} <= set(lines[0])


def test_log_json_contains_generated_request_id(api_client, log_urls, capture):
    _, stream = capture
    response = api_client.get("/_test/log/")
    assert json_lines(stream)[0]["request_id"] == response[HEADER]


def test_request_id_is_reset_after_the_request(api_client, log_urls, capture):
    logger, stream = capture
    api_client.get("/_test/log/", HTTP_X_REQUEST_ID="trace-0002")
    stream.truncate(0)
    stream.seek(0)
    logger.info("hors requête")
    assert json_lines(stream)[0]["request_id"] == "-"


def test_requests_do_not_leak_ids_into_each_other(api_client, log_urls, capture):
    _, stream = capture
    api_client.get("/_test/log/", HTTP_X_REQUEST_ID="trace-aaaa")
    api_client.get("/_test/log/", HTTP_X_REQUEST_ID="trace-bbbb")
    assert [line["request_id"] for line in json_lines(stream)] == ["trace-aaaa", "trace-bbbb"]


def test_celery_publish_propagates_current_request_id(api_client, log_urls):
    response = api_client.get("/_test/publish/", HTTP_X_REQUEST_ID="trace-pub1")
    assert response.json() == {"request_id": "trace-pub1"}


def test_celery_publish_without_request_adds_no_header():
    headers: dict = {}
    before_task_publish.send(sender="t", headers=headers)
    assert "request_id" not in headers


def test_celery_task_runs_with_the_publisher_request_id(capture):
    logger, stream = capture
    task = SimpleNamespace(request=SimpleNamespace(get=lambda key, default=None: "trace-task"))
    task_prerun.send(sender="demo", task_id="1", task=task, args=(), kwargs={})
    logger.info("dans la tâche")
    task_postrun.send(sender="demo", task_id="1", task=task, args=(), kwargs={}, retval=None)
    logger.info("après la tâche")
    first, second = json_lines(stream)
    assert first["request_id"] == "trace-task"
    assert second["request_id"] == "-"


def test_access_log_records_method_path_status_and_duration(api_client):
    logger, stream = console_capture("boutik224.access")
    try:
        api_client.get("/api/v1/health/", HTTP_X_REQUEST_ID="trace-acc1")
    finally:
        logger.handlers = []
    (line,) = json_lines(stream)
    assert line["method"] == "GET"
    assert line["path"] == "/api/v1/health/"
    assert line["status"] in (200, 503)
    assert line["duration_ms"] >= 0
    assert line["request_id"] == "trace-acc1"


def test_access_log_skips_probes_and_metrics(api_client):
    logger, stream = console_capture("boutik224.access")
    try:
        api_client.get("/health/live/")
        api_client.get("/metrics")
    finally:
        logger.handlers = []
    assert stream.getvalue() == ""
