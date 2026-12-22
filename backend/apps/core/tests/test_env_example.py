"""BE-011-b / m4 : `.env.example` documente les variables ajoutées par BE-011-a et BE-011-b."""

import re
from pathlib import Path

import pytest
from django.conf import settings

EXAMPLE = Path(settings.BASE_DIR) / ".env.example"

REQUIRED = [
    # BE-011-a : envoi des SMS OTP en arrière-plan, gunicorn
    "OTP_SMS_MAX_ATTEMPTS",
    "OTP_SMS_RETRY_DELAY",
    "GUNICORN_WORKERS",
    "WEB_CONCURRENCY",
    "GUNICORN_THREADS",
    "GUNICORN_TIMEOUT",
    # BE-011-b : métriques multi-processus
    "PROMETHEUS_MULTIPROC_DIR",
    "METRICS_EXTRA_MULTIPROC_DIRS",
    "METRICS_ENABLED",
    "METRICS_ALLOWED_NETWORKS",
]


def _mentioned() -> set[str]:
    return set(re.findall(r"\b([A-Z][A-Z0-9_]{3,})=", EXAMPLE.read_text()))


@pytest.mark.parametrize("name", REQUIRED)
def test_variable_is_documented(name):
    assert name in _mentioned()


def test_example_holds_no_real_secret():
    for line in EXAMPLE.read_text().splitlines():
        if line.startswith(("OTP_HASH_KEY=", "JWT_SIGNING_KEY=", "FIELD_ENCRYPTION_KEYS=")):
            assert line.split("=", 1)[1] == ""


def test_bounds_of_gunicorn_values_are_documented():
    text = EXAMPLE.read_text()
    for bound in ("32", "16", "300"):
        assert bound in text
