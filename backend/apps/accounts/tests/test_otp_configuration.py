"""Configuration : clé de hash obligatoire en prod, fournisseur SMS explicite, code non prédictible."""

import importlib
import sys

import pytest
from django.core.exceptions import ImproperlyConfigured

from apps.accounts import otp


def _import_prod(monkeypatch, **env):
    base = {
        "DJANGO_ALLOWED_HOSTS": "boutik224.example",
        "OTP_HASH_KEY": "prod-otp-key-0123456789abcdef0123456789",
        "SMS_SENDER": "apps.core.sms_providers.InMemorySmsSender",
    }
    base.update(env)
    for name in ("OTP_HASH_KEY", "SMS_SENDER"):
        monkeypatch.delenv(name, raising=False)
    for name, value in base.items():
        if value is not None:
            monkeypatch.setenv(name, value)
    for module in ("config.settings.prod", "config.settings.base"):
        monkeypatch.delitem(sys.modules, module, raising=False)
    try:
        return importlib.import_module("config.settings.prod")
    finally:
        for module in ("config.settings.prod", "config.settings.base"):
            sys.modules.pop(module, None)


def test_prod_requires_otp_hash_key(monkeypatch):
    with pytest.raises(ImproperlyConfigured):
        _import_prod(monkeypatch, OTP_HASH_KEY=None)


def test_prod_requires_explicit_sms_sender(monkeypatch):
    with pytest.raises(ImproperlyConfigured):
        _import_prod(monkeypatch, SMS_SENDER=None)


@pytest.mark.parametrize(
    "sender",
    ["apps.core.sms_providers.DevFileSmsSender", "apps.core.sms_providers.InMemorySmsSender"],
)
def test_prod_refuses_non_production_sms_senders(monkeypatch, sender):
    with pytest.raises(ImproperlyConfigured):
        _import_prod(monkeypatch, SMS_SENDER=sender)


def test_prod_accepts_a_real_sender_path(monkeypatch):
    prod = _import_prod(monkeypatch, SMS_SENDER="apps.sms_provider.Real")
    assert prod.SMS_SENDER == "apps.sms_provider.Real"


def test_short_hash_key_is_refused_at_startup(settings):
    settings.OTP_HASH_KEY = "trop-court"
    with pytest.raises(ImproperlyConfigured):
        otp.check_configuration()


def test_valid_hash_key_passes(settings):
    settings.OTP_HASH_KEY = "x" * 40
    otp.check_configuration()


def test_hash_key_equal_to_blind_index_key_is_refused(settings):
    settings.OTP_HASH_KEY = settings.BLIND_INDEX_KEY
    with pytest.raises(ImproperlyConfigured):
        otp.check_configuration()


def test_generate_code_is_six_digits_from_secrets(monkeypatch):
    seen = []

    def fake_randbelow(limit):
        seen.append(limit)
        return 7

    monkeypatch.setattr("apps.accounts.otp.secrets.randbelow", fake_randbelow)
    assert otp.generate_code() == "000007"
    assert seen == [1_000_000]


def test_otp_module_does_not_use_random_module():
    import inspect

    source = inspect.getsource(otp)
    assert "import random" not in source
    assert "from random" not in source
