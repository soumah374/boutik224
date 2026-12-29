"""Orange Money en production : absent ou complet, jamais partiel (BE-046)."""

from pathlib import Path

import pytest
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from apps.core.tests.prod_env import import_prod

ORANGE = {
    "ORANGE_MONEY_BASE_URL": "https://api.operator.example",
    "ORANGE_MONEY_COUNTRY": "gn",
    "ORANGE_MONEY_CLIENT_ID": "id-factice",
    "ORANGE_MONEY_CLIENT_SECRET": "secret-factice",
    "ORANGE_MONEY_MERCHANT_KEY": "cle-factice",
}
OPTIONAL = [
    "ORANGE_MONEY_CURRENCY",
    "ORANGE_MONEY_SANDBOX",
    "ORANGE_MONEY_ALLOWED_IPS",
    "ORANGE_MONEY_CONNECT_TIMEOUT",
    "ORANGE_MONEY_READ_TIMEOUT",
    "PAYMENT_RETURN_URL",
    "PAYMENT_WEBHOOK_ORDER_LIMIT",
    "PAYMENT_WEBHOOK_IP_LIMIT",
    "PAYMENT_WEBHOOK_WINDOW_SECONDS",
]


@pytest.fixture(autouse=True)
def _clean_environment(monkeypatch):
    for name in [*ORANGE, *OPTIONAL]:
        monkeypatch.delenv(name, raising=False)


def test_prod_starts_without_orange_money(monkeypatch):
    assert import_prod(monkeypatch).ORANGE_MONEY_BASE_URL == ""


def test_prod_accepts_a_complete_configuration(monkeypatch):
    prod = import_prod(monkeypatch, **ORANGE, ORANGE_MONEY_ALLOWED_IPS="203.0.113.0/24")

    assert prod.ORANGE_MONEY_ALLOWED_IPS == ["203.0.113.0/24"]
    assert prod.PAYMENT_RETURN_URL == "https://boutik224.example/paiements/retour"


@pytest.mark.parametrize("name", list(ORANGE))
def test_prod_refuses_a_partial_configuration(monkeypatch, name):
    with pytest.raises(ImproperlyConfigured, match=name):
        import_prod(monkeypatch, **{**ORANGE, name: None})


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("ORANGE_MONEY_BASE_URL", "http://api.operator.example"),
        ("ORANGE_MONEY_COUNTRY", "../x"),
        ("ORANGE_MONEY_ALLOWED_IPS", "pas-une-adresse"),
        ("PAYMENT_RETURN_URL", "http://boutik224.example/retour"),
        ("PAYMENT_RETURN_URL", "https://boutik224.example/retour?a=1"),
        ("PAYMENT_RETURN_URL", "https://boutik224.example/retour#a"),
        ("ORANGE_MONEY_COUNTRY", "dev"),
        ("ORANGE_MONEY_CURRENCY", "OUV"),
    ],
)
def test_prod_refuses_an_unsafe_value_without_quoting_it(monkeypatch, name, value):
    with pytest.raises(ImproperlyConfigured, match=name) as caught:
        import_prod(monkeypatch, **{**ORANGE, name: value})

    assert value not in str(caught.value)


def test_a_network_list_written_with_spaces_is_cleaned(monkeypatch):
    networks = "203.0.113.0/24, 198.51.100.0/24 ,"

    prod = import_prod(monkeypatch, **ORANGE, ORANGE_MONEY_ALLOWED_IPS=networks)

    assert prod.ORANGE_MONEY_ALLOWED_IPS == ["203.0.113.0/24", "198.51.100.0/24"]


def test_the_sandbox_needs_an_explicit_setting(monkeypatch):
    sandbox = {**ORANGE, "ORANGE_MONEY_COUNTRY": "dev", "ORANGE_MONEY_CURRENCY": "OUV"}

    prod = import_prod(monkeypatch, **sandbox, ORANGE_MONEY_SANDBOX="true")

    assert prod.ORANGE_MONEY_COUNTRY == "dev"


def test_no_webhook_secret_is_asked_anymore():
    assert not hasattr(settings, "ORANGE_MONEY_WEBHOOK_SECRET")


@pytest.mark.parametrize("name", [*ORANGE, *OPTIONAL])
def test_the_variable_is_documented(name):
    assert f"{name}=" in (Path(settings.BASE_DIR) / ".env.example").read_text()
