"""BE-014-a : le canal e-mail en production est éteint ou complètement et sûrement réglé."""

import pytest
from django.core.exceptions import ImproperlyConfigured

from .prod_env import boot_prod, import_prod

SMTP = {
    "EMAIL_PROVIDER": "smtp",
    "EMAIL_SMTP_HOST": "smtp.example.com",
    "EMAIL_SMTP_PORT": "587",
    "EMAIL_SMTP_USERNAME": "boutik",
    "EMAIL_SMTP_PASSWORD": "prod-smtp-password-not-a-real-secret",
    "EMAIL_SMTP_SECURITY": "starttls",
    "EMAIL_FROM": "ne-pas-repondre@example.com",
}
NONE = dict.fromkeys(SMTP)


def test_without_any_setting_the_channel_is_off(monkeypatch):
    assert import_prod(monkeypatch, **NONE).EMAIL_PROVIDER == ""


def test_complete_smtp_is_accepted(monkeypatch):
    prod = import_prod(monkeypatch, **SMTP)
    assert prod.EMAIL_PROVIDER == "smtp"


def test_implicit_tls_is_accepted(monkeypatch):
    prod = import_prod(monkeypatch, **{**SMTP, "EMAIL_SMTP_SECURITY": "tls"})
    assert prod.EMAIL_SMTP_SECURITY == "tls"


@pytest.mark.parametrize("missing", sorted(set(SMTP) - {"EMAIL_SMTP_SECURITY"}))
def test_partial_configuration_is_refused(monkeypatch, missing):
    with pytest.raises(ImproperlyConfigured, match="EMAIL_") as caught:
        import_prod(monkeypatch, **{**SMTP, missing: None})
    assert SMTP["EMAIL_SMTP_PASSWORD"] not in str(caught.value)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("EMAIL_PROVIDER", "dev_file"),
        ("EMAIL_PROVIDER", "memory"),
        ("EMAIL_PROVIDER", "pigeon"),
        ("EMAIL_SMTP_SECURITY", "none"),
        ("EMAIL_SMTP_SECURITY", ""),
        ("EMAIL_SMTP_PORT", "0"),
        ("EMAIL_SMTP_PORT", "smtp"),
        ("EMAIL_SMTP_HOST", "localhost"),
        ("EMAIL_SMTP_PASSWORD", "dev-only-password"),
        ("EMAIL_FROM", "pas une adresse"),
        ("EMAIL_FROM", "a@example.com\r\nBcc: b@example.com"),
    ],
)
def test_unsafe_configuration_is_refused(monkeypatch, name, value):
    with pytest.raises(ImproperlyConfigured, match=name):
        import_prod(monkeypatch, **{**SMTP, name: value})


def test_real_startup_refuses_a_single_smtp_setting():
    result = boot_prod(EMAIL_SMTP_HOST="smtp.example.com")
    assert result.returncode != 0
    assert "EMAIL_PROVIDER" in result.stderr
