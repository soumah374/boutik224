"""BE-011-a / M2 : nombre de workers et délais de gunicorn réglables par l'environnement."""

import runpy
from pathlib import Path

import pytest
from django.conf import settings

BACKEND = Path(settings.BASE_DIR)
CONF = BACKEND / "gunicorn.conf.py"
VARIABLES = ("GUNICORN_WORKERS", "WEB_CONCURRENCY", "GUNICORN_THREADS", "GUNICORN_TIMEOUT")


def load(monkeypatch, **env) -> dict:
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
