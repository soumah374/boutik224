"""BE-014-a : envoi d'e-mails derrière une interface de fournisseur (aucun envoi réel)."""

import json
import logging
import smtplib
import ssl

import pytest
from django.core.exceptions import ImproperlyConfigured

from apps.core import mailer

from . import email_helpers as h

TO = "awa@example.com"


@pytest.fixture
def smtp(settings, monkeypatch):
    h.reset()
    monkeypatch.setattr(smtplib, "SMTP", h.FakeSmtp)
    monkeypatch.setattr(smtplib, "SMTP_SSL", h.FakeSmtpSsl)
    settings.EMAIL_PROVIDER = "smtp"
    settings.EMAIL_SMTP_HOST = "smtp.example.com"
    settings.EMAIL_SMTP_PORT = "587"
    settings.EMAIL_SMTP_USERNAME = "boutik"
    settings.EMAIL_SMTP_PASSWORD = "mot-de-passe-factice"
    settings.EMAIL_SMTP_SECURITY = "starttls"
    settings.EMAIL_SMTP_TIMEOUT = 4.0
    settings.EMAIL_FROM = "ne-pas-repondre@example.com"
    yield settings
    h.reset()


def send(to=TO, subject="Boutik224 : votre code", text="Votre code est 123456."):
    mailer.send_email(to, subject, text, purpose="otp")


def test_channel_is_off_without_provider(settings):
    settings.EMAIL_PROVIDER = ""
    assert mailer.email_is_enabled() is False
    with pytest.raises(mailer.EmailPermanentError):
        send()


def test_memory_provider_keeps_the_message(email_outbox):
    send()
    assert [(m.to, m.subject, m.text, m.purpose) for m in email_outbox] == [
        (TO, "Boutik224 : votre code", "Votre code est 123456.", "otp")
    ]


def test_unknown_provider_is_refused(settings):
    settings.EMAIL_PROVIDER = "pigeon"
    with pytest.raises(ImproperlyConfigured):
        send()


def test_smtp_sends_plain_text_over_starttls(smtp):
    send()
    (server,) = h.FakeSmtp.instances
    assert (server.host, server.port, server.timeout) == ("smtp.example.com", 587, 4.0)
    assert server.calls == ["connect", "starttls", "login", "send", "quit"]
    assert server.context.verify_mode == ssl.CERT_REQUIRED
    assert server.context.check_hostname is True
    (message,) = server.messages
    assert message["To"] == TO
    assert message["From"] == "Boutik224 <ne-pas-repondre@example.com>"
    assert message["Subject"] == "Boutik224 : votre code"
    assert message.get_content_type() == "text/plain"
    assert message.get_content().strip() == "Votre code est 123456."
    assert message["Auto-Submitted"] == "auto-generated"


def test_smtp_over_implicit_tls(smtp):
    smtp.EMAIL_SMTP_SECURITY = "tls"
    smtp.EMAIL_SMTP_PORT = "465"
    send()
    (server,) = h.FakeSmtpSsl.instances
    assert server.calls == ["connect", "login", "send", "quit"]
    assert server.context.verify_mode == ssl.CERT_REQUIRED


def test_smtp_never_sends_in_clear(smtp):
    smtp.EMAIL_SMTP_SECURITY = "none"
    with pytest.raises(ImproperlyConfigured):
        send()
    assert h.FakeSmtp.instances == []


@pytest.mark.parametrize(
    ("to", "subject"),
    [
        ("awa@example.com\r\nBcc: tiers@example.com", "Code"),
        ("awa@example.com, tiers@example.com", "Code"),
        (TO, "Code\r\nBcc: tiers@example.com"),
    ],
)
def test_header_injection_is_impossible(smtp, to, subject):
    with pytest.raises(mailer.EmailPermanentError) as caught:
        send(to=to, subject=subject)
    assert "tiers" not in str(caught.value)
    assert all(server.messages == [] for server in h.FakeSmtp.instances)


@pytest.mark.parametrize(
    ("step", "failure", "expected"),
    [
        ("connect", TimeoutError("timed out"), mailer.EmailTemporaryError),
        ("connect", ConnectionRefusedError(), mailer.EmailTemporaryError),
        ("starttls", smtplib.SMTPNotSupportedError("no STARTTLS"), mailer.EmailPermanentError),
        ("starttls", ssl.SSLCertVerificationError("bad"), mailer.EmailTemporaryError),
        ("login", smtplib.SMTPAuthenticationError(535, b"bad"), mailer.EmailTemporaryError),
        ("send", smtplib.SMTPServerDisconnected("gone"), mailer.EmailTemporaryError),
        ("send", smtplib.SMTPDataError(451, b"later"), mailer.EmailTemporaryError),
        ("send", smtplib.SMTPDataError(554, b"no"), mailer.EmailPermanentError),
        (
            "send",
            smtplib.SMTPRecipientsRefused({TO: (550, b"awa@example.com unknown")}),
            mailer.EmailPermanentError,
        ),
        (
            "send",
            smtplib.SMTPRecipientsRefused({TO: (450, b"greylisted")}),
            mailer.EmailTemporaryError,
        ),
    ],
)
def test_smtp_failures_are_typed_and_carry_no_personal_data(
    smtp, caplog, step, failure, expected
):
    h.FakeSmtp.failure = {step: failure}
    caplog.set_level(logging.DEBUG)
    with pytest.raises(expected) as caught:
        send()
    # Ni message ni cause : l'adresse figure dans les erreurs de smtplib.
    assert "awa" not in str(caught.value)
    assert caught.value.__cause__ is None and caught.value.__suppress_context__
    assert "awa" not in caplog.text and "123456" not in caplog.text


def test_dev_file_writes_locally_and_only_in_debug(settings, tmp_path):
    settings.EMAIL_PROVIDER = "dev_file"
    settings.EMAIL_DEV_OUTBOX_FILE = str(tmp_path / "mail.jsonl")
    settings.DEBUG = False
    with pytest.raises(ImproperlyConfigured):
        send()
    settings.DEBUG = True
    send()
    entry = json.loads((tmp_path / "mail.jsonl").read_text())
    assert (entry["to"], entry["message"]) == (TO, "Votre code est 123456.")
    assert (tmp_path / "mail.jsonl").stat().st_mode & 0o777 == 0o600


def test_unwritable_dev_file_is_a_permanent_error(settings, tmp_path):
    settings.EMAIL_PROVIDER = "dev_file"
    settings.EMAIL_DEV_OUTBOX_FILE = str(tmp_path / "absent" / "mail.jsonl")
    settings.DEBUG = True
    with pytest.raises(mailer.EmailPermanentError):
        send()
