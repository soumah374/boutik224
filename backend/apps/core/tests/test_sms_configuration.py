"""Sélection des fournisseurs par réglage ; contrôles de la production."""

import importlib
import sys

import pytest
from django.core.exceptions import ImproperlyConfigured

from apps.core.sms import get_sms_provider, provider_by_name
from apps.core.sms_adapters import AggregatorSmsProvider, OperatorSmsProvider
from apps.core.sms_failover import FailoverSmsProvider
from apps.core.sms_providers import DevFileSmsSender, InMemorySmsSender

PROD_ENV = {
    "DJANGO_ALLOWED_HOSTS": "boutik224.example",
    "OTP_HASH_KEY": "prod-otp-key-0123456789abcdef0123456789",
    "SMS_PROVIDERS": "aggregator,operator",
    "SMS_AGGREGATOR_BASE_URL": "https://agg.example.test/api",
    "SMS_AGGREGATOR_API_KEY": "agg-prod-key-not-a-real-secret",
    "SMS_AGGREGATOR_SENDER_ID": "Boutik224",
    "SMS_OPERATOR_BASE_URL": "https://op.example.test/gw",
    "SMS_OPERATOR_API_KEY": "op-prod-key-not-a-real-secret",
    "SMS_OPERATOR_SENDER_ID": "Boutik224",
}


def import_prod(monkeypatch, **env):
    values = {**PROD_ENV, **env}
    for name in PROD_ENV:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv("SMS_SENDER", raising=False)
    for name, value in values.items():
        if value is not None:
            monkeypatch.setenv(name, value)
    for module in ("config.settings.prod", "config.settings.base"):
        monkeypatch.delitem(sys.modules, module, raising=False)
    try:
        return importlib.import_module("config.settings.prod")
    finally:
        for module in ("config.settings.prod", "config.settings.base"):
            sys.modules.pop(module, None)


# ------------------------------------------------------------------ sélection


def test_provider_is_a_failover_over_the_configured_order(sms_http):
    provider = get_sms_provider()
    assert isinstance(provider, FailoverSmsProvider)
    assert [type(p) for p in provider.providers] == [AggregatorSmsProvider, OperatorSmsProvider]
    sms_http.SMS_PROVIDERS = ["operator", "aggregator"]
    assert [p.name for p in get_sms_provider().providers] == ["operator", "aggregator"]


def test_aliases_resolve_to_non_real_providers(settings):
    assert isinstance(provider_by_name("memory"), InMemorySmsSender)
    assert isinstance(provider_by_name("dev_file"), DevFileSmsSender)


def test_test_settings_use_the_in_memory_provider():
    assert [p.name for p in get_sms_provider().providers] == ["memory"]


def test_empty_provider_list_is_a_configuration_error(settings):
    settings.SMS_PROVIDERS = []
    with pytest.raises(ImproperlyConfigured, match="SMS_PROVIDERS"):
        get_sms_provider()


def test_unknown_alias_is_a_configuration_error(settings):
    settings.SMS_PROVIDERS = ["twilio-like"]
    with pytest.raises(ImproperlyConfigured, match="twilio-like"):
        get_sms_provider()


# ------------------------------------------------------------------ production


def test_prod_accepts_both_real_providers(monkeypatch):
    prod = import_prod(monkeypatch)
    assert prod.SMS_PROVIDERS == ["aggregator", "operator"]


def test_prod_accepts_a_single_real_provider(monkeypatch):
    prod = import_prod(monkeypatch, SMS_PROVIDERS="operator")
    assert prod.SMS_PROVIDERS == ["operator"]


def test_prod_requires_sms_providers(monkeypatch):
    with pytest.raises(ImproperlyConfigured):
        import_prod(monkeypatch, SMS_PROVIDERS=None)


@pytest.mark.parametrize(
    "providers", ["memory", "dev_file", "aggregator,dev_file", "memory,operator"]
)
def test_prod_refuses_memory_and_file_providers(monkeypatch, providers):
    with pytest.raises(ImproperlyConfigured, match="réel"):
        import_prod(monkeypatch, SMS_PROVIDERS=providers)


def test_prod_refuses_unknown_alias_and_empty_list(monkeypatch):
    with pytest.raises(ImproperlyConfigured):
        import_prod(monkeypatch, SMS_PROVIDERS="inconnu")
    with pytest.raises(ImproperlyConfigured):
        import_prod(monkeypatch, SMS_PROVIDERS=" , ")


@pytest.mark.parametrize(
    "missing",
    [
        "SMS_AGGREGATOR_BASE_URL",
        "SMS_AGGREGATOR_API_KEY",
        "SMS_AGGREGATOR_SENDER_ID",
        "SMS_OPERATOR_BASE_URL",
        "SMS_OPERATOR_API_KEY",
        "SMS_OPERATOR_SENDER_ID",
    ],
)
def test_prod_requires_the_values_of_every_listed_provider(monkeypatch, missing):
    with pytest.raises(ImproperlyConfigured, match=missing):
        import_prod(monkeypatch, **{missing: None})


def test_prod_does_not_require_values_of_unlisted_provider(monkeypatch):
    import_prod(
        monkeypatch,
        SMS_PROVIDERS="aggregator",
        SMS_OPERATOR_BASE_URL=None,
        SMS_OPERATOR_API_KEY=None,
        SMS_OPERATOR_SENDER_ID=None,
    )


def test_prod_requires_https(monkeypatch):
    with pytest.raises(ImproperlyConfigured, match="https"):
        import_prod(monkeypatch, SMS_AGGREGATOR_BASE_URL="http://agg.example.test/api")


def test_prod_error_does_not_echo_the_api_key(monkeypatch):
    with pytest.raises(ImproperlyConfigured) as excinfo:
        import_prod(monkeypatch, SMS_AGGREGATOR_BASE_URL="http://x", SMS_PROVIDERS="aggregator")
    assert "agg-prod-key" not in str(excinfo.value)
