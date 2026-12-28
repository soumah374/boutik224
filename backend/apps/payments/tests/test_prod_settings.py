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
    "ORANGE_MONEY_WEBHOOK_SECRET": "Zk3-vQ9xWp7LmB2rT8yHnC5dJ1sF6gA4",
}
OPTIONAL = [
    "ORANGE_MONEY_CURRENCY",
    "ORANGE_MONEY_ALLOWED_IPS",
    "ORANGE_MONEY_CONNECT_TIMEOUT",
    "ORANGE_MONEY_READ_TIMEOUT",
    "PAYMENT_RETURN_URL",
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
        ("ORANGE_MONEY_WEBHOOK_SECRET", "court"),
        ("ORANGE_MONEY_WEBHOOK_SECRET", "test-only-webhook-secret-0123456789abcdef"),
        ("ORANGE_MONEY_ALLOWED_IPS", "pas-une-adresse"),
        ("PAYMENT_RETURN_URL", "http://boutik224.example/retour"),
    ],
)
def test_prod_refuses_an_unsafe_value_without_quoting_it(monkeypatch, name, value):
    with pytest.raises(ImproperlyConfigured, match=name) as caught:
        import_prod(monkeypatch, **{**ORANGE, name: value})

    assert value not in str(caught.value)


@pytest.mark.parametrize("name", [*ORANGE, *OPTIONAL])
def test_the_variable_is_documented(name):
    assert f"{name}=" in (Path(settings.BASE_DIR) / ".env.example").read_text()
