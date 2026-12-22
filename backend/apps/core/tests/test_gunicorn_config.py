"""BE-011-a / M2 : nombre de workers et délais de gunicorn réglables par l'environnement."""

import runpy
from pathlib import Path

import pytest
from django.conf import settings

BACKEND = Path(settings.BASE_DIR)
CONF = BACKEND / "gunicorn.conf.py"
VARIABLES = ("GUNICORN_WORKERS", "WEB_CONCURRENCY", "GUNICORN_THREADS", "GUNICORN_TIMEOUT")


def load(monkeypatch, **env) -> dict:
    # La configuration définit PROMETHEUS_MULTIPROC_DIR : ne pas laisser fuir dans les autres tests.
    monkeypatch.setenv("PROMETHEUS_MULTIPROC_DIR", "")
    monkeypatch.delenv("PROMETHEUS_MULTIPROC_DIR")
    for name in VARIABLES:
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    return runpy.run_path(str(CONF))


def test_defaults_are_reasonable(monkeypatch):
    conf = load(monkeypatch)
    assert conf["bind"] == "0.0.0.0:8000"
    assert conf["workers"] == 3
    assert conf["threads"] == 2
    assert conf["worker_class"] == "gthread"
    assert conf["timeout"] == 30


def test_timeout_leaves_room_for_the_sms_failover_budget_default():
    # L'envoi SMS ne passe plus par la requête ; le délai reste plus long que le budget de bascule
    # au cas où un autre point d'entrée appellerait un fournisseur en synchrone.
    assert settings.SMS_FAILOVER_BUDGET_SECONDS < 30


def test_workers_threads_and_timeout_come_from_the_environment(monkeypatch):
    conf = load(monkeypatch, GUNICORN_WORKERS="5", GUNICORN_THREADS="4", GUNICORN_TIMEOUT="45")
    assert (conf["workers"], conf["threads"], conf["timeout"]) == (5, 4, 45)


def test_web_concurrency_is_accepted_as_a_fallback(monkeypatch):
    assert load(monkeypatch, WEB_CONCURRENCY="6")["workers"] == 6
    assert load(monkeypatch, WEB_CONCURRENCY="6", GUNICORN_WORKERS="2")["workers"] == 2


@pytest.mark.parametrize("value", ["0", "-1", "abc", "", "1.5"])
def test_invalid_values_fall_back_to_defaults(monkeypatch, value):
    conf = load(monkeypatch, GUNICORN_WORKERS=value, GUNICORN_THREADS=value, GUNICORN_TIMEOUT=value)
    assert (conf["workers"], conf["threads"], conf["timeout"]) == (3, 2, 30)


def test_dockerfile_starts_gunicorn_with_the_config_file():
    dockerfile = (BACKEND / "Dockerfile").read_text()
    cmd = [line for line in dockerfile.splitlines() if line.startswith("CMD")][-1]
    assert "gunicorn" in cmd
    assert "gunicorn.conf.py" in cmd
    assert "config.wsgi:application" in cmd


# ------------------------------------------------------------------ BE-011-b : m1 et m2


@pytest.mark.parametrize("value", ["²", "³", "١٢", "５", "1_0", " 5"])
def test_non_ascii_or_malformed_digits_are_ignored_not_fatal(monkeypatch, value):
    """m1 : `str.isdigit()` accepte les exposants et les chiffres Unicode (int() plante)."""
    conf = load(monkeypatch, GUNICORN_WORKERS=value, GUNICORN_THREADS=value, GUNICORN_TIMEOUT=value)
    assert (conf["workers"], conf["threads"], conf["timeout"]) == (3, 2, 30)


def test_non_ascii_digits_do_not_hide_the_fallback_variable(monkeypatch):
    assert load(monkeypatch, GUNICORN_WORKERS="²", WEB_CONCURRENCY="4")["workers"] == 4


@pytest.mark.parametrize(
    ("name", "key", "maximum"),
    [
        ("GUNICORN_WORKERS", "workers", 32),
        ("GUNICORN_THREADS", "threads", 16),
        ("GUNICORN_TIMEOUT", "timeout", 300),
    ],
)
def test_values_are_capped_at_documented_bounds(monkeypatch, name, key, maximum):
    """m2 : une faute de frappe (99999999) ne doit pas lancer des millions de processus."""
    assert load(monkeypatch, **{name: str(maximum)})[key] == maximum
    assert load(monkeypatch, **{name: str(maximum + 1)})[key] == maximum
    assert load(monkeypatch, **{name: "99999999"})[key] == maximum


def test_web_concurrency_is_capped_too(monkeypatch):
    assert load(monkeypatch, WEB_CONCURRENCY="500")["workers"] == 32


def test_bounds_are_documented_in_the_config_file():
    text = CONF.read_text()
    for bound in ("32", "16", "300"):
        assert bound in text


def test_absurdly_long_number_is_capped_not_fatal(monkeypatch):
    """Au-delà de 4300 chiffres, `int()` lève ValueError : la valeur doit être plafonnée."""
    try:
        workers = load(monkeypatch, GUNICORN_WORKERS="9" * 5000)["workers"]
    except ValueError as exc:  # comportement fautif : le démarrage plante
        workers = f"plantage : {exc}"
    assert workers == 32
