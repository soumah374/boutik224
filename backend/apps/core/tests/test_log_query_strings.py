"""Aucune chaîne de requête dans les logs, quelle que soit la route (BE-030, revue QA).

Elle porte ce que l'utilisateur a saisi et sa position (`?q=...&lat=...&lng=...`). Les sorties
sont celles du handler « console » réellement configuré (filtres et formateur).
"""

import logging

import pytest
from django.test import Client
from gunicorn.http.errors import (  # type: ignore[import-untyped]
    InvalidHeader,
    InvalidHeaderName,
    InvalidHTTPVersion,
    InvalidRequestLine,
    InvalidRequestMethod,
    LimitRequestHeaders,
)

from apps.core.tests.log_helpers import console_capture, json_lines, without_noise

QUERY = "q=plombier&lat=9.54512&lng=-13.67534&nom=o'brien"
SECRETS = ("plombier", "9.54512", "13.67534", "brien")


def _assert_absent(raw: str) -> None:
    assert raw, "rien n'a été journalisé"
    for secret in SECRETS:
        assert secret not in raw, raw


@pytest.fixture
def capture():
    """Capture un logger, puis le remet dans l'état où il était."""
    saved = []

    def start(name: str):
        logger = logging.getLogger(name)
        saved.append((logger, logger.handlers, logger.propagate, logger.level))
        return console_capture(name)[1]

    yield start
    for logger, handlers, propagate, level in saved:
        logger.handlers, logger.propagate = handlers, propagate
        logger.setLevel(level)


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("path", "status"),
    [
        (f"/api/v1/search/?{QUERY}&cursor=perime", 404),
        (f"/api/v1/search/?{QUERY}&radius_km=500", 400),
        (f"/api/v1/inconnue/?{QUERY}", 404),
        (f"/api/v1/shops/999999/?{QUERY}", 404),
    ],
)
def test_refused_requests_are_logged_without_their_query(capture, path, status):
    stream = capture("django.request")

    assert Client().get(path).status_code == status

    _assert_absent(stream.getvalue())
    assert path.split("?")[0] in stream.getvalue()  # le chemin reste lisible


@pytest.mark.django_db
def test_rate_limited_request_is_logged_without_its_query(capture, settings):
    settings.API_THROTTLE_ANON_PER_MINUTE = 0
    stream = capture("django.request")

    assert Client().get(f"/api/v1/search/?{QUERY}").status_code == 429

    _assert_absent(stream.getvalue())


@pytest.mark.django_db
def test_server_error_is_logged_without_its_query(capture, monkeypatch):
    from apps.search import selectors

    def broken(*args, **kwargs):
        raise RuntimeError(f"échec sur https://api.example.test/v1?{QUERY} puis /x?{QUERY}")

    monkeypatch.setattr(selectors, "search", broken)
    stream = capture("django.request")

    response = Client(raise_request_exception=False).get(f"/api/v1/search/?{QUERY}")

    assert response.status_code == 500
    _assert_absent(stream.getvalue())
    assert "RuntimeError" in stream.getvalue()


def test_disallowed_host_is_logged_without_its_query(capture):
    stream = capture("django.security.DisallowedHost")

    response = Client().get(f"/api/v1/search/?{QUERY}", headers={"host": "evil.example"})

    assert response.status_code == 400
    _assert_absent(stream.getvalue())


def test_message_args_extra_and_traceback_lose_their_query(capture):
    stream = capture("tests.query")
    logger = logging.getLogger("tests.query")

    logger.warning(f'"GET /api/v1/x/?{QUERY} HTTP/1.1" 200')
    logger.warning("appel %s", f"http://host.test?{QUERY}")
    logger.warning("appel sans chemin ?%s", QUERY)
    logger.warning(
        "extra",
        extra={"url": f"/x?{QUERY}", "query_string": QUERY, "data": {"QUERY_STRING": QUERY}},
    )
    try:
        raise ValueError(f"url /x?{QUERY}")
    except ValueError:
        logger.exception("trace", stack_info=True)

    _assert_absent(stream.getvalue())
    assert "/api/v1/x/?[REDACTED]" in json_lines(stream)[0]["message"]


@pytest.mark.parametrize(
    "text",
    [
        "Prêt ? Oui.",
        "Que faire?",
        "Voir /aide ?",
        "a/b? peut-être",
        "regex (?=x) refusée",
    ],
)
def test_ordinary_question_marks_are_kept(capture, text):
    stream = capture("tests.query")

    logging.getLogger("tests.query").warning(text)

    assert json_lines(stream)[0]["message"] == text


@pytest.mark.parametrize("name", ["django", "django.server", "gunicorn.error"])
def test_server_loggers_cannot_write_without_the_redaction(name):
    """Sans cela, gunicorn (« Error handling request <url> ») et le handler de développement de
    Django écrivent hors du masquage."""
    from django.conf import settings

    config = settings.LOGGING["loggers"][name]
    handlers = config["handlers"]

    if not handlers:
        assert config["propagate"] is True  # repris par la racine, masquée
    for handler in handlers:
        assert "redact" in settings.LOGGING["handlers"][handler]["filters"]
    assert handlers or name == "django"


@pytest.mark.parametrize(
    "line",
    [
        "appel /x?phone=621 23 45 67 refusé",
        "?phone=+224 621 23 45 67",
        "GET /x?q=a&tel=621 234 567 HTTP/1.1",
    ],
)
def test_a_phone_with_unencoded_spaces_is_masked_in_full(capture, line):
    stream = capture("tests.query")

    logging.getLogger("tests.query").warning(line, extra={"url": line})

    raw = without_noise(stream.getvalue())  # l'horodatage peut porter « ,621 »
    for fragment in ("621", "23 45", "45 67", "234 567"):
        assert fragment not in raw, raw


@pytest.mark.parametrize(
    "error",
    [
        InvalidHTTPVersion("SECRET lat=9.54512 HTTP/1.1"),
        InvalidRequestLine("GET /api/v1/search/?q=mot SECRET"),
        InvalidRequestMethod("SECRET"),
        InvalidHeader("COOKIE: SECRET"),
        InvalidHeaderName("SECRET nom"),
        LimitRequestHeaders("SECRET"),
    ],
    ids=lambda error: type(error).__name__,
)
def test_a_malformed_request_is_logged_without_its_text(capture, error):
    """Le message exact de gunicorn (`workers/base.py`, `handle_error`)."""
    stream = capture("gunicorn.error")

    logging.getLogger("gunicorn.error").warning(f"Invalid request from ip=::1: {error}")

    (line,) = json_lines(stream)
    assert "SECRET" not in line["message"] and "9.54512" not in line["message"]
    assert line["message"].startswith("Invalid request from ip=::1: ")
    assert line["message"].endswith("[REDACTED]")


def test_other_gunicorn_messages_are_kept(capture):
    stream = capture("gunicorn.error")

    logging.getLogger("gunicorn.error").warning("Worker exiting (pid: 12)")

    assert json_lines(stream)[0]["message"] == "Worker exiting (pid: 12)"


@pytest.mark.parametrize(
    ("message", "kept"),
    [
        ("Request Line is too large (9000 > 4094)", "Request Line is too large"),
        ("Contradictory scheme headers", "Contradictory scheme headers"),
    ],
)
def test_the_error_name_is_kept_when_gunicorn_writes_no_colon(capture, message, kept):
    stream = capture("gunicorn.error")

    logging.getLogger("gunicorn.error").warning(f"Invalid request from ip=::1: {message}")

    assert json_lines(stream)[0]["message"].startswith(f"Invalid request from ip=::1: {kept}")
