"""Fichier de log des codes OTP, réservé au développement local."""

import importlib
import json
import logging
import stat

import pytest

from apps.accounts import services
from apps.core.tests.log_helpers import records_text
from apps.core.tests.prod_env import import_prod

from .admin_otp_helpers import REASON, make_issuer
from .otp_helpers import PHONE, code_in, request_otp


@pytest.fixture
def otp_file(settings, tmp_path):
    """Fichier activé comme en développement, dans un répertoire temporaire à créer."""
    path = tmp_path / "logs" / "otp.log"
    settings.DEBUG = True
    settings.OTP_DEV_LOG_FILE = str(path)
    return path


@pytest.fixture
def root_records():
    """Ce qui atteint les handlers de la racine. `caplog` ne convient pas : pytest l'attache
    aussi aux loggers sans propagation."""
    records: list[logging.LogRecord] = []
    spy = logging.Handler()
    spy.emit = records.append
    root = logging.getLogger()
    level = root.level
    root.addHandler(spy)
    root.setLevel(logging.DEBUG)
    yield records
    root.removeHandler(spy)
    root.setLevel(level)


def _everything(records) -> str:
    return records_text(records)


def _lines(path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_sent_code_is_written_with_masked_recipient(api_client, sms_outbox, otp_file):
    assert request_otp(api_client).status_code == 202

    [line] = _lines(otp_file)
    assert line["message"] == "otp_code"
    assert line["code"] == code_in(sms_outbox[0].message)
    assert line["recipient"] == "**56"
    assert line["timestamp"]
    for form in ("622123456", PHONE):
        assert form not in otp_file.read_text()


def test_file_is_private(api_client, sms_outbox, otp_file):
    request_otp(api_client)
    assert stat.S_IMODE(otp_file.stat().st_mode) == 0o600
    assert stat.S_IMODE(otp_file.parent.stat().st_mode) == 0o700


def test_each_send_appends_a_line(api_client, sms_outbox, otp_file):
    request_otp(api_client)
    request_otp(api_client)
    assert [line["code"] for line in _lines(otp_file)] == [code_in(m.message) for m in sms_outbox]


def test_disabled_by_default(settings, api_client, sms_outbox, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    settings.DEBUG = True
    assert settings.OTP_DEV_LOG_FILE == ""
    request_otp(api_client)
    assert len(sms_outbox) == 1
    assert list(tmp_path.iterdir()) == []


def test_nothing_written_without_debug(api_client, sms_outbox, otp_file, settings):
    settings.DEBUG = False
    request_otp(api_client)
    assert len(sms_outbox) == 1
    assert not otp_file.parent.exists()


def test_code_does_not_reach_other_loggers(api_client, sms_outbox, otp_file, root_records):
    request_otp(api_client)

    code = code_in(sms_outbox[0].message)
    assert code in otp_file.read_text()
    assert root_records  # le journal d'accès, au moins, est bien arrivé à la racine
    assert code not in _everything(root_records)
    assert logging.getLogger("boutik224.otp_dev").propagate is False


def test_unwritable_file_does_not_block_the_sms(
    api_client, sms_outbox, settings, tmp_path, capsys, root_records
):
    blocker = tmp_path / "not-a-directory"
    blocker.write_text("")
    settings.DEBUG = True
    settings.OTP_DEV_LOG_FILE = str(blocker / "otp.log")

    assert request_otp(api_client).status_code == 202

    code = code_in(sms_outbox[0].message)
    errors = capsys.readouterr().err
    assert "Logging error" in errors  # l'échec d'écriture est signalé, sans le code
    assert code not in errors
    assert code not in _everything(root_records)


def test_staff_relayed_code_is_not_written(db, otp_file):
    issued = services.issue_admin_otp(make_issuer(), PHONE, REASON)
    assert issued.code
    assert not otp_file.exists()


# ------------------------------------------------------------------ réglages
def test_base_settings_ignore_the_environment(monkeypatch):
    monkeypatch.setenv("OTP_DEV_LOG_FILE", "/tmp/fuite.log")  # noqa: S108
    from config.settings import base

    assert not base.OTP_DEV_LOG_FILE


def test_dev_settings_enable_the_file_inside_the_backend(monkeypatch):
    monkeypatch.delenv("OTP_DEV_LOG_FILE", raising=False)
    dev = importlib.reload(importlib.import_module("config.settings.dev"))
    assert str(dev.BASE_DIR / "logs" / "otp.log") == dev.OTP_DEV_LOG_FILE


def test_prod_settings_cannot_enable_the_file(monkeypatch):
    prod = import_prod(monkeypatch, OTP_DEV_LOG_FILE="/tmp/fuite.log")  # noqa: S108
    assert prod.OTP_DEV_LOG_FILE == ""
    assert prod.DEBUG is False
