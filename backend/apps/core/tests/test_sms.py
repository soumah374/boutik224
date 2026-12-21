"""Port SMS : sélection par réglage, faux fournisseur, fournisseur de développement."""

import json
import logging
import stat

import pytest
from django.core.exceptions import ImproperlyConfigured

from apps.core.sms import SmsDeliveryError, get_sms_sender
from apps.core.sms_providers import DevFileSmsSender, InMemorySmsSender


def test_sender_is_selected_by_setting(settings):
    settings.SMS_SENDER = "apps.core.sms_providers.InMemorySmsSender"
    assert isinstance(get_sms_sender(), InMemorySmsSender)
    settings.SMS_SENDER = "apps.core.sms_providers.DevFileSmsSender"
    assert isinstance(get_sms_sender(), DevFileSmsSender)


def test_in_memory_sender_records_messages(sms_outbox):
    InMemorySmsSender().send("+224622123456", "Bonjour")
    assert [(m.to, m.message) for m in sms_outbox] == [("+224622123456", "Bonjour")]


def test_delivery_error_is_an_exception():
    assert issubclass(SmsDeliveryError, Exception)


@pytest.fixture
def dev_outbox(settings, tmp_path):
    settings.DEBUG = True
    settings.SMS_DEV_OUTBOX_FILE = str(tmp_path / "sms.jsonl")
    return tmp_path / "sms.jsonl"


def test_dev_sender_appends_json_lines_to_local_file(dev_outbox):
    sender = DevFileSmsSender()
    sender.send("+224622123456", "code 123456")
    sender.send("+224622123457", "code 654321")
    lines = [json.loads(line) for line in dev_outbox.read_text().splitlines()]
    assert [(entry["to"], entry["message"]) for entry in lines] == [
        ("+224622123456", "code 123456"),
        ("+224622123457", "code 654321"),
    ]
    assert all("sent_at" in entry for entry in lines)


def test_dev_sender_file_is_private(dev_outbox):
    DevFileSmsSender().send("+224622123456", "code 123456")
    assert stat.S_IMODE(dev_outbox.stat().st_mode) == 0o600


def test_dev_sender_never_writes_message_or_phone_to_logs(dev_outbox, caplog):
    caplog.set_level(logging.DEBUG)
    DevFileSmsSender().send("+224622123456", "votre code est 481516")
    logged = " ".join(r.getMessage() + str(r.__dict__) for r in caplog.records)
    assert "481516" not in logged
    assert "622123456" not in logged


def test_dev_sender_refuses_to_run_outside_debug(settings, tmp_path):
    settings.DEBUG = False
    settings.SMS_DEV_OUTBOX_FILE = str(tmp_path / "sms.jsonl")
    with pytest.raises(ImproperlyConfigured):
        DevFileSmsSender().send("+224622123456", "code 123456")
    assert not (tmp_path / "sms.jsonl").exists()


def test_dev_sender_reports_unwritable_file_without_leaking_content(settings, tmp_path):
    settings.DEBUG = True
    settings.SMS_DEV_OUTBOX_FILE = str(tmp_path / "absent" / "sms.jsonl")
    with pytest.raises(SmsDeliveryError) as excinfo:
        DevFileSmsSender().send("+224622123456", "code 481516")
    assert "481516" not in str(excinfo.value)
    assert "622123456" not in str(excinfo.value)
