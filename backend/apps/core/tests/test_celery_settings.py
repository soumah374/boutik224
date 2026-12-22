"""BE-001-b (m1) : `config/celery.py` ne retombe jamais silencieusement sur les réglages de dev.

Un worker ou un beat lancé sans `DJANGO_SETTINGS_MODULE` doit appliquer les mêmes contrôles de
démarrage que l'API (wsgi/asgi : production par défaut). Le développement l'indique
explicitement (compose.yaml, manage.py).
"""

import os
import subprocess
import sys

import yaml

from apps.core.tests.prod_env import BACKEND_DIR, PROD_ENV

READ_BROKER = "from config.celery import app; print(app.conf.broker_url)"


def _run(code: str, *, settings_module: str | None, extra: dict[str, str]):
    env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG", "TMPDIR")}
    env.update(extra)
    if settings_module is not None:
        env["DJANGO_SETTINGS_MODULE"] = settings_module
    return subprocess.run(  # noqa: S603
        [sys.executable, "-c", code],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )


def test_celery_without_settings_module_applies_the_production_checks():
    # Environnement qui démarrerait en dev (clé de développement, comme compose.yaml) mais que la
    # production refuse : un repli silencieux vers dev le laisserait passer.
    extra = {**PROD_ENV, "DJANGO_SECRET_KEY": "dev-only-insecure-key"}
    result = _run(READ_BROKER, settings_module=None, extra=extra)
    assert result.returncode != 0
    assert "ImproperlyConfigured" in result.stderr


def test_celery_without_settings_module_starts_with_a_valid_production_environment():
    extra = {**PROD_ENV, "CELERY_BROKER_URL": "redis://broker.internal:6379/1"}
    result = _run(READ_BROKER, settings_module=None, extra=extra)
    assert result.returncode == 0, result.stderr[-1500:]
    assert result.stdout.strip() == "redis://broker.internal:6379/1"


def test_celery_selects_the_production_module_by_default():
    code = "import os; import config.celery; print(os.environ['DJANGO_SETTINGS_MODULE'])"
    result = _run(code, settings_module=None, extra={})
    assert result.returncode == 0, result.stderr[-1500:]
    assert result.stdout.strip() == "config.settings.prod"


def test_celery_keeps_an_explicit_settings_module():
    code = "import os; import config.celery; print(os.environ['DJANGO_SETTINGS_MODULE'])"
    result = _run(code, settings_module="config.settings.dev", extra={})
    assert result.returncode == 0, result.stderr[-1500:]
    assert result.stdout.strip() == "config.settings.dev"


def test_compose_sets_the_settings_module_for_every_service_running_django():
    # Le worker et beat partagent l'environnement de l'API (ancre YAML), qui fixe dev. On compare
    # l'environnement résolu de chaque service, pas le texte du fichier.
    services = yaml.safe_load((BACKEND_DIR / "compose.yaml").read_text())["services"]
    for name in ("api", "worker", "beat"):
        environment = services[name]["environment"]
        assert environment["DJANGO_SETTINGS_MODULE"] == "config.settings.dev", name
