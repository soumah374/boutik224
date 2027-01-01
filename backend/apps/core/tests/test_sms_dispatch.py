"""Envoi journalisé (`send_sms`) : SmsLog, bascule de bout en bout avec `responses`, statuts."""

import logging

import pytest
import requests
import responses
from django.db import DatabaseError
from django.forms.models import model_to_dict
from freezegun import freeze_time

from apps.core.crypto import blind_index
from apps.core.models import SmsLog
from apps.core.sms import (
    SmsAllProvidersFailedError,
    SmsPermanentError,
    SmsStatus,
)
from apps.core.sms_service import refresh_pending_statuses, refresh_sms_status, send_sms
from apps.core.tests.log_helpers import without_noise
from apps.core.tests.sms_helpers import (
    AGG_BASE,
    AGG_KEY,
    AGG_SEND,
    CODE,
    OP_BASE,
    OP_KEY,
    OP_SEND,
    TEXT,
    TO,
    agg_ok,
    op_ok,
)

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("sms_http")]


def everything_in(log: SmsLog) -> str:
    stored = repr(model_to_dict(log)) + repr(SmsLog.objects.filter(pk=log.pk).values().get())
    return without_noise(stored)  # dates à la microseconde, empreinte du destinataire


def assert_no_secret(rendered: str) -> None:
    for secret in (CODE, "622123456", TO, AGG_KEY, OP_KEY, "votre code", "Ne le partagez"):
        assert secret not in rendered


@responses.activate
def test_success_with_primary_makes_one_http_call_and_writes_the_log():
    agg_ok("agg-9")
    result = send_sms(TO, TEXT, purpose="otp")
    assert len(responses.calls) == 1
    assert (result.provider, result.provider_message_id) == ("aggregator", "agg-9")
    log = SmsLog.objects.get()
    assert (log.purpose, log.provider, log.provider_message_id, log.status) == (
        "otp",
        "aggregator",
        "agg-9",
        "queued",
    )
    assert log.recipient_hash == blind_index(TO)
    assert log.recipient_hint == "**56"
    assert log.error_type == ""
    assert len(log.attempts) == 1
    attempt = log.attempts[0]
    assert (attempt["provider"], attempt["outcome"], attempt["http_status"]) == (
        "aggregator",
        "success",
        200,
    )
    assert isinstance(attempt["duration_ms"], int)
    assert_no_secret(everything_in(log))


@responses.activate
def test_5xx_of_primary_falls_back_and_log_keeps_both_attempts():
    responses.post(AGG_SEND, status=503)
    op_ok("op-5")
    result = send_sms(TO, TEXT, purpose="otp")
    assert [c.request.url for c in responses.calls] == [AGG_SEND, OP_SEND]
    assert (result.provider, result.provider_message_id) == ("operator", "op-5")
    log = SmsLog.objects.get()
    assert (log.provider, log.provider_message_id, log.status) == ("operator", "op-5", "queued")
    assert [
        (a["provider"], a["outcome"], a["http_status"], a["error_type"]) for a in log.attempts
    ] == [
        ("aggregator", "temporary_error", 503, "http_5xx"),
        ("operator", "success", 200, ""),
    ]
    assert_no_secret(everything_in(log))


@pytest.mark.parametrize(
    "exception", [requests.exceptions.ConnectTimeout(), requests.exceptions.ReadTimeout()]
)
@responses.activate
def test_timeout_of_primary_falls_back(exception):
    responses.post(AGG_SEND, body=exception)
    op_ok()
    result = send_sms(TO, TEXT, purpose="otp")
    assert result.provider == "operator"
    log = SmsLog.objects.get()
    assert [(a["outcome"], a["error_type"]) for a in log.attempts] == [
        ("temporary_error", "timeout"),
        ("success", ""),
    ]
    assert responses.calls[0].request.req_kwargs["timeout"] == (1.5, 2.5)
    assert responses.calls[1].request.req_kwargs["timeout"] == (1.0, 3.0)


@responses.activate
def test_definitive_4xx_does_not_fall_back_and_is_logged_as_failed():
    responses.post(AGG_SEND, status=422, json={"error": "invalid recipient"})
    op_ok()
    with pytest.raises(SmsPermanentError):
        send_sms(TO, TEXT, purpose="otp")
    assert len(responses.calls) == 1
    log = SmsLog.objects.get()
    assert (log.provider, log.provider_message_id, log.status) == ("", "", "failed")
    assert log.error_type == "http_4xx"
    assert [(a["provider"], a["outcome"], a["http_status"]) for a in log.attempts] == [
        ("aggregator", "permanent_error", 422)
    ]


@responses.activate
def test_all_providers_failing_raises_and_writes_a_failed_log():
    responses.post(AGG_SEND, status=500)
    responses.post(OP_SEND, body=requests.exceptions.ConnectTimeout())
    with pytest.raises(SmsAllProvidersFailedError) as excinfo:
        send_sms(TO, TEXT, purpose="otp")
    assert len(excinfo.value.attempts) == 2
    log = SmsLog.objects.get()
    assert (log.status, log.provider, log.error_type) == ("failed", "", "all_providers_failed")
    assert [a["outcome"] for a in log.attempts] == ["temporary_error", "temporary_error"]
    assert_no_secret(everything_in(log))


@responses.activate
def test_log_write_failure_does_not_lose_a_sent_sms(monkeypatch, caplog):
    agg_ok()

    def broken(**kwargs):
        raise DatabaseError("db down " + TO)

    monkeypatch.setattr("apps.core.sms_service.SmsLog.objects.create", broken)
    caplog.set_level(logging.DEBUG)
    result = send_sms(TO, TEXT, purpose="otp")
    assert result.provider == "aggregator"
    messages = " ".join(r.getMessage() for r in caplog.records)
    assert "sms_log_write_failed" in messages
    assert "622123456" not in messages


def test_dev_provider_is_logged_too(settings, sms_outbox):
    settings.SMS_PROVIDERS = ["memory"]
    send_sms(TO, TEXT, purpose="otp")
    log = SmsLog.objects.get()
    assert (log.provider, log.status) == ("memory", "queued")
    assert sms_outbox[0].purpose == "otp"


# ------------------------------------------------------------------ statuts


def make_log(**kwargs) -> SmsLog:
    values = {
        "purpose": "otp",
        "provider": "aggregator",
        "provider_message_id": "agg-1",
        "status": "queued",
        "recipient_hash": blind_index(TO),
        "attempts": [],
    }
    values.update(kwargs)
    return SmsLog.objects.create(**values)


@responses.activate
def test_refresh_updates_the_log_from_the_provider_status():
    responses.get(f"{AGG_BASE}/v1/messages/agg-1", json={"status": "delivered"})
    log = make_log()
    with freeze_time("2026-12-21 10:00:00"):
        assert refresh_sms_status(log) == SmsStatus.DELIVERED
    log.refresh_from_db()
    assert log.status == "delivered"
    assert log.status_checked_at.isoformat().startswith("2026-12-21T10:00:00")


@responses.activate
def test_refresh_uses_the_provider_that_sent_the_message():
    responses.get(f"{OP_BASE}/sms/outbound/op-1", json={"state": "FAILED"})
    log = make_log(provider="operator", provider_message_id="op-1")
    assert refresh_sms_status(log) == SmsStatus.FAILED
    assert len(responses.calls) == 1


@responses.activate
def test_refresh_keeps_final_statuses_without_http_call():
    log = make_log(status="delivered")
    assert refresh_sms_status(log) == SmsStatus.DELIVERED
    assert len(responses.calls) == 0


def test_refresh_skips_logs_without_provider_message_id():
    log = make_log(provider="", provider_message_id="", status="failed")
    assert refresh_sms_status(log) == SmsStatus.FAILED


@responses.activate
def test_refresh_provider_error_leaves_status_unchanged_and_never_raises():
    responses.get(f"{AGG_BASE}/v1/messages/agg-1", status=503)
    log = make_log(status="sent")
    assert refresh_sms_status(log) == SmsStatus.SENT
    log.refresh_from_db()
    assert log.status == "sent"
    assert log.status_checked_at is None


@responses.activate
def test_refresh_unknown_provider_status_is_recorded_as_unknown():
    responses.get(f"{AGG_BASE}/v1/messages/agg-1", json={"status": "???"})
    log = make_log(status="sent")
    assert refresh_sms_status(log) == SmsStatus.UNKNOWN


@responses.activate
def test_periodic_refresh_only_touches_recent_pending_logs():
    with freeze_time("2026-12-21 09:00:00"):
        recent = make_log(provider_message_id="agg-1", status="queued")
        sent = make_log(provider_message_id="agg-2", status="sent")
        done = make_log(provider_message_id="agg-3", status="delivered")
    with freeze_time("2026-12-19 09:00:00"):
        old = make_log(provider_message_id="agg-4", status="queued")
    responses.get(f"{AGG_BASE}/v1/messages/agg-1", json={"status": "delivered"})
    responses.get(f"{AGG_BASE}/v1/messages/agg-2", json={"status": "failed"})
    with freeze_time("2026-12-21 10:00:00"):
        assert refresh_pending_statuses() == 2
    for log, expected in (
        (recent, "delivered"),
        (sent, "failed"),
        (done, "delivered"),
        (old, "queued"),
    ):
        log.refresh_from_db()
        assert log.status == expected


@responses.activate
def test_periodic_refresh_respects_the_batch_limit():
    for index in range(5):
        make_log(provider_message_id=f"agg-{index}")
        responses.get(f"{AGG_BASE}/v1/messages/agg-{index}", json={"status": "sent"})
    assert refresh_pending_statuses(limit=3) == 3


@responses.activate
def test_celery_task_and_beat_entry(settings):
    from apps.core.tasks import refresh_sms_statuses

    make_log()
    responses.get(f"{AGG_BASE}/v1/messages/agg-1", json={"status": "delivered"})
    assert refresh_sms_statuses() == 1
    entry = settings.CELERY_BEAT_SCHEDULE["sms-status-refresh"]
    assert entry["task"] == "apps.core.tasks.refresh_sms_statuses"


def test_unexpected_provider_exception_is_logged_as_failed_and_reraised(monkeypatch):
    class Broken:
        name = "broken"

        def send(self, to, text, *, purpose):
            raise RuntimeError(f"bug {TEXT} {TO}")

    monkeypatch.setattr("apps.core.sms_service.get_sms_provider", lambda: Broken())
    with pytest.raises(RuntimeError):
        send_sms(TO, TEXT, purpose="otp")
    log = SmsLog.objects.get()
    assert (log.status, log.error_type, log.attempts) == ("failed", "RuntimeError", [])
    assert_no_secret(everything_in(log))
