"""BE-007-a (M2) : les logs de `get_task_logger` passent par le masquage et le format JSON."""

import json
import logging

import pytest
from celery import Celery
from celery.signals import after_setup_logger, after_setup_task_logger
from celery.utils.log import get_task_logger

from apps.core import celery_signals
from apps.core.log_filters import RedactingJsonFormatter, RedactionFilter
from apps.core.request_context import RequestIdFilter

pytestmark = pytest.mark.django_db(transaction=False)

task_logger = get_task_logger("apps.core.tests.be007a")


@pytest.fixture
def worker_task_logging(tmp_path):
    """Configure les loggers de tâche comme un worker réel (Celery), vers un fichier."""
    app = Celery("be007a-test", set_as_current=False)
    logfile = tmp_path / "worker.log"
    celery_task = logging.getLogger("celery.task")
    saved = (list(celery_task.handlers), celery_task.propagate, celery_task.level)
    app.log.setup_task_loggers(loglevel=logging.INFO, logfile=str(logfile), colorize=False)
    yield logfile
    for handler in list(celery_task.handlers):
        handler.close()
    celery_task.handlers, celery_task.propagate, celery_task.level = saved


def _lines(logfile):
    return [line for line in logfile.read_text().splitlines() if line.strip()]


def test_task_logger_output_is_json_and_masked(worker_task_logging):
    task_logger.info("sms to +224621234567 token=abc123 Bearer abc.def")
    task_logger.warning("task logger 621 23 45 67 url=/x?phone=%2B224621234567")
    lines = _lines(worker_task_logging)
    assert len(lines) == 2
    records = [json.loads(line) for line in lines]  # JSON valide, pas le texte Celery
    raw = "\n".join(lines)
    assert not any(number in raw for number in ("621234567", "621 23 45 67"))
    assert "abc123" not in raw and "abc.def" not in raw
    assert records[0]["message"].startswith("sms to [PHONE]")
    assert records[0]["level"] == "INFO"
    assert records[0]["name"] == "apps.core.tests.be007a"
    assert "request_id" in records[0]


def test_task_logger_extra_and_exception_are_masked(worker_task_logging):
    try:
        raise ValueError("échec pour +224621234567")
    except ValueError:
        task_logger.exception("boom", extra={"phone": "621234567", "otp": "123456"})
    out = "\n".join(_lines(worker_task_logging))
    assert "621234567" not in out
    assert '"123456"' not in out
    assert "[PHONE]" in out


def test_task_logger_carries_request_id_of_the_producer(worker_task_logging):
    from apps.core.request_context import reset_request_id, set_request_id

    token = set_request_id("req-abc-123")
    try:
        task_logger.info("dans la tâche")
    finally:
        reset_request_id(token)
    assert json.loads(_lines(worker_task_logging)[0])["request_id"] == "req-abc-123"


def test_every_handler_of_the_task_logger_is_protected(worker_task_logging):
    # Les handlers de capture de pytest et le NullHandler ne sont pas ceux posés par Celery.
    handlers = [
        h for h in logging.getLogger("celery.task").handlers if isinstance(h, logging.FileHandler)
    ]
    assert handlers
    for handler in handlers:
        assert isinstance(handler.formatter, RedactingJsonFormatter)
        kinds = {type(f) for f in handler.filters}
        assert {RedactionFilter, RequestIdFilter} <= kinds


def test_worker_logger_signal_also_protects_handlers(tmp_path):
    """`after_setup_logger` (logger racine du worker) reçoit le même traitement."""
    logger = logging.getLogger("be007a.worker")
    handler = logging.FileHandler(tmp_path / "root.log")
    logger.handlers = [handler]
    try:
        after_setup_logger.send(
            sender=None,
            logger=logger,
            loglevel=20,
            logfile=None,
            format="%(message)s",
            colorize=False,
        )
        assert isinstance(handler.formatter, RedactingJsonFormatter)
    finally:
        handler.close()
        logger.handlers = []


def test_protection_is_idempotent(worker_task_logging):
    logger = logging.getLogger("celery.task")
    for _ in range(2):
        after_setup_task_logger.send(
            sender=None,
            logger=logger,
            loglevel=20,
            logfile=None,
            format="%(message)s",
            colorize=False,
        )
    for handler in logger.handlers:
        assert sum(isinstance(f, RedactionFilter) for f in handler.filters) == 1
        assert sum(isinstance(f, RequestIdFilter) for f in handler.filters) == 1


def test_connect_registers_receivers_once():
    celery_signals.connect()
    celery_signals.connect()
    assert after_setup_task_logger.has_listeners()
    assert after_setup_logger.has_listeners()


def test_fallback_formatter_is_used_without_console_handler(tmp_path, monkeypatch):
    """Sans handler « console » de référence, un formateur JSON masquant est tout de même posé."""
    monkeypatch.setattr(celery_signals, "_console_handler", lambda: None)
    logger = logging.getLogger("be007a.fallback")
    handler = logging.FileHandler(tmp_path / "f.log")
    logger.handlers = [handler]
    logger.propagate = False
    logger.setLevel(logging.INFO)
    try:
        after_setup_logger.send(
            sender=None,
            logger=logger,
            loglevel=20,
            logfile=None,
            format="%(message)s",
            colorize=False,
        )
        logger.info("sms vers +224621234567")
        handler.flush()
        record = json.loads((tmp_path / "f.log").read_text())
        assert record["message"] == "sms vers [PHONE]"
    finally:
        handler.close()
        logger.handlers = []
