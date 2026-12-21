"""Port SMS : sélection par réglage, faux fournisseur, fournisseur de développement."""

import json
import logging
import stat

import pytest
from django.core.exceptions import ImproperlyConfigured

from apps.core.sms import SmsDeliveryError, SmsStatus, SmsTemporaryError
from apps.core.sms_providers import DevFileSmsSender, InMemorySmsSender


def test_in_memory_sender_records_messages(sms_outbox):
    result = InMemorySmsSender().send("+224622123456", "Bonjour", purpose="otp")
    assert [(m.to, m.message, m.purpose) for m in sms_outbox] == [
        ("+224622123456", "Bonjour", "otp")
    ]
    assert (result.provider, result.status) == ("memory", SmsStatus.QUEUED)
    assert result.provider_message_id


def test_in_memory_sender_can_simulate_a_failure(sms_outbox):
    InMemorySmsSender.failure = SmsTemporaryError("panne simulée", error_type="http_5xx")
    with pytest.raises(SmsTemporaryError):
        InMemorySmsSender().send("+224622123456", "Bonjour", purpose="otp")
    assert sms_outbox == []
    InMemorySmsSender.clear()
    assert InMemorySmsSender.failure is None


def test_in_memory_sender_status_is_configurable():
    InMemorySmsSender.statuses["mem-1"] = SmsStatus.FAILED
    assert InMemorySmsSender().status("mem-1") == SmsStatus.FAILED
    assert InMemorySmsSender().status("autre") == SmsStatus.DELIVERED


def test_delivery_error_is_an_exception():
    assert issubclass(SmsDeliveryError, Exception)


@pytest.fixture
def dev_outbox(settings, tmp_path):
    settings.DEBUG = True
    settings.SMS_DEV_OUTBOX_FILE = str(tmp_path / "sms.jsonl")
    return tmp_path / "sms.jsonl"


def test_dev_sender_appends_json_lines_to_local_file(dev_outbox):
    sender = DevFileSmsSender()
    sender.send("+224622123456", "code 123456", purpose="otp")
    sender.send("+224622123457", "code 654321", purpose="otp")
    lines = [json.loads(line) for line in dev_outbox.read_text().splitlines()]
    assert [(entry["to"], entry["message"]) for entry in lines] == [
        ("+224622123456", "code 123456"),
        ("+224622123457", "code 654321"),
    ]
    assert all("sent_at" in entry for entry in lines)


def test_dev_sender_file_is_private(dev_outbox):
    DevFileSmsSender().send("+224622123456", "code 123456", purpose="otp")
    assert stat.S_IMODE(dev_outbox.stat().st_mode) == 0o600


def test_dev_sender_never_writes_message_or_phone_to_logs(dev_outbox, caplog):
    caplog.set_level(logging.DEBUG)
    DevFileSmsSender().send("+224622123456", "votre code est 481516", purpose="otp")
    logged = " ".join(r.getMessage() + str(r.__dict__) for r in caplog.records)
    assert "481516" not in logged
    assert "622123456" not in logged


def test_dev_sender_refuses_to_run_outside_debug(settings, tmp_path):
    settings.DEBUG = False
    settings.SMS_DEV_OUTBOX_FILE = str(tmp_path / "sms.jsonl")
    with pytest.raises(ImproperlyConfigured):
        DevFileSmsSender().send("+224622123456", "code 123456", purpose="otp")
    assert not (tmp_path / "sms.jsonl").exists()


def test_dev_sender_reports_unwritable_file_without_leaking_content(settings, tmp_path):
    settings.DEBUG = True
    settings.SMS_DEV_OUTBOX_FILE = str(tmp_path / "absent" / "sms.jsonl")
    with pytest.raises(SmsDeliveryError) as excinfo:
        DevFileSmsSender().send("+224622123456", "code 481516", purpose="otp")
    assert "481516" not in str(excinfo.value)
    assert "622123456" not in str(excinfo.value)


def test_dev_sender_status_is_sent_and_result_is_typed(dev_outbox):
    sender = DevFileSmsSender()
    result = sender.send("+224622123456", "code 123456", purpose="otp")
    assert (result.provider, result.status) == ("dev_file", SmsStatus.SENT)
    assert sender.status(result.provider_message_id) == SmsStatus.SENT
