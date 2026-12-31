"""BE-066 : prix unitaire des SMS par fournisseur, réglé dans la configuration."""

import os
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest
from django.core.exceptions import ImproperlyConfigured

from apps.core.sms import PROVIDER_CLASSES
from config.settings.prod_checks import FREE_SMS_PROVIDERS, PRICED_SMS_PROVIDERS, parse_sms_prices

BACKEND = Path(__file__).resolve().parents[3]


def test_prices_are_read_per_provider():
    assert parse_sms_prices(" aggregator:250 , operator:180.5 ") == {
        "aggregator": Decimal("250"),
        "operator": Decimal("180.5"),
    }


@pytest.mark.parametrize("raw", ["", "  "])
def test_no_price_is_allowed(raw):
    assert parse_sms_prices(raw) == {}


@pytest.mark.parametrize(
    "raw",
    [
        "aggregator",
        "aggregator:",
        ":250",
        "aggregator:abc",
        "aggregator:0",
        "aggregator:-5",
        "aggregator:NaN",
        "aggregator:Infinity",
        "aggregator:1000001",
        "twilio:250",
        "dev_file:10",
        "memory:10",
        "aggregator:250,aggregator:300",
        "aggregator:250,",
    ],
)
def test_a_wrong_price_is_refused(raw):
    with pytest.raises(ImproperlyConfigured, match="SMS_UNIT_PRICES_GNF"):
        parse_sms_prices(raw)


def test_every_provider_is_either_priced_or_free():
    assert set(PROVIDER_CLASSES) == PRICED_SMS_PROVIDERS | FREE_SMS_PROVIDERS
    assert not PRICED_SMS_PROVIDERS & FREE_SMS_PROVIDERS


def test_a_wrong_price_stops_the_start():
    done = subprocess.run(
        [sys.executable, "-c", "import django; django.setup()"],
        cwd=BACKEND,
        env={**os.environ, "SMS_UNIT_PRICES_GNF": "aggregator:-1"},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )

    assert done.returncode != 0
    assert "SMS_UNIT_PRICES_GNF" in done.stderr
