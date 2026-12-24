"""Durées d'expiration et d'archivage (BE-025) : réglages validés au démarrage."""

import os
import subprocess
import sys

import pytest
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from config.settings.prod_checks import validate_int_range

NAMES = {
    "LISTING_EXPIRY_DAYS": (60, 7, 730),
    "LISTING_ARCHIVE_AFTER_DAYS": (90, 7, 730),
    "LISTING_LIFECYCLE_BATCH_SIZE": (50, 1, 500),
    "LISTING_LIFECYCLE_MAX_SECONDS": (600, 10, 1500),
}


@pytest.mark.parametrize("name", NAMES)
def test_the_default_values(name):
    assert getattr(settings, name) == NAMES[name][0]


@pytest.mark.parametrize("raw", ["7", " 730 "])
def test_the_bounds_are_accepted(raw):
    assert validate_int_range("X", raw, 7, 730) == int(raw)


@pytest.mark.parametrize("raw", ["6", "731", "-1", "0", "", "60.5", "soixante"])
def test_a_wrong_value_is_refused_by_name(raw):
    with pytest.raises(ImproperlyConfigured, match="LISTING_EXPIRY_DAYS"):
        validate_int_range("LISTING_EXPIRY_DAYS", raw, 7, 730)


@pytest.mark.parametrize("name", NAMES)
def test_startup_fails_on_a_wrong_value(name):
    """Le réglage est contrôlé au chargement, pas à la première exécution de la tâche."""
    result = subprocess.run(
        [sys.executable, "-c", "import django; django.setup()"],
        env={**os.environ, "DJANGO_SETTINGS_MODULE": "config.settings.test", name: "0"},
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0
    assert name in result.stderr
