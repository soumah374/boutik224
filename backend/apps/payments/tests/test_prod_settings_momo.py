"""MTN MoMo en production : absent ou complet, jamais partiel (BE-047)."""

from pathlib import Path

import pytest
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from apps.core.tests.prod_env import import_prod

from .momo import SETTINGS

OPTIONAL = [
    "MTN_MOMO_CURRENCY",
    "MTN_MOMO_SANDBOX",
    "MTN_MOMO_ALLOWED_IPS",
    "MTN_MOMO_CONNECT_TIMEOUT",
    "MTN_MOMO_READ_TIMEOUT",
    "PAYMENT_PAYER_LIMIT",
    "PAYMENT_PAYER_WINDOW_SECONDS",
]


@pytest.fixture(autouse=True)
def _clean_environment(monkeypatch):
    for name in [*SETTINGS, *OPTIONAL]:
        monkeypatch.delenv(name, raising=False)


def test_prod_starts_without_mtn_momo(monkeypatch):
    assert import_prod(monkeypatch).MTN_MOMO_BASE_URL == ""


def test_prod_accepts_a_complete_configuration(monkeypatch):
    prod = import_prod(monkeypatch, **SETTINGS, MTN_MOMO_ALLOWED_IPS="203.0.113.0/24, ")
    assert prod.MTN_MOMO_ALLOWED_IPS == ["203.0.113.0/24"]


@pytest.mark.parametrize("name", list(SETTINGS))
def test_prod_refuses_a_partial_configuration(monkeypatch, name):
    with pytest.raises(ImproperlyConfigured, match=name):
        import_prod(monkeypatch, **{**SETTINGS, name: None})


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("MTN_MOMO_BASE_URL", "http://momo.example.test"),
        ("MTN_MOMO_TARGET_ENVIRONMENT", "sandbox"),
        ("MTN_MOMO_CURRENCY", "EUR"),
        ("MTN_MOMO_ALLOWED_IPS", "pas-une-adresse"),
    ],
)
def test_prod_refuses_an_unsafe_value(monkeypatch, name, value):
    with pytest.raises(ImproperlyConfigured, match=name):
        import_prod(monkeypatch, **{**SETTINGS, name: value})


def test_the_sandbox_needs_an_explicit_setting(monkeypatch):
    sandbox = {"MTN_MOMO_TARGET_ENVIRONMENT": "sandbox", "MTN_MOMO_CURRENCY": "EUR"}
    prod = import_prod(monkeypatch, **{**SETTINGS, **sandbox}, MTN_MOMO_SANDBOX="true")
    assert prod.MTN_MOMO_CURRENCY == "EUR"


@pytest.mark.parametrize("name", [*SETTINGS, *OPTIONAL])
def test_the_variable_is_documented(name):
    assert f"{name}=" in (Path(settings.BASE_DIR) / ".env.example").read_text()
