"""Réglages refusés au démarrage (BE-033, QA 6)."""

import pytest
from django.core.exceptions import ImproperlyConfigured

from apps.core.tests.prod_env import import_prod


@pytest.mark.parametrize("value", ["0", "-1", "59", "abc"])
def test_sms_quota_window_is_validated(monkeypatch, value):
    with pytest.raises(ImproperlyConfigured, match="TRANSACTION_SMS_WINDOW_SECONDS"):
        import_prod(monkeypatch, TRANSACTION_SMS_WINDOW_SECONDS=value)


@pytest.mark.parametrize("name", ["SHOP", "PHONE", "GLOBAL"])
def test_sms_quota_limits_are_validated(monkeypatch, name):
    with pytest.raises(ImproperlyConfigured, match=f"TRANSACTION_SMS_{name}_LIMIT"):
        import_prod(monkeypatch, **{f"TRANSACTION_SMS_{name}_LIMIT": "-1"})


def test_valid_values_are_accepted(monkeypatch):
    prod = import_prod(monkeypatch, TRANSACTION_SMS_WINDOW_SECONDS="3600")
    assert prod.TRANSACTION_SMS_WINDOW_SECONDS == 3600
