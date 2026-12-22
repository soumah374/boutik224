"""BE-011-b / B-1 : gunicorn SANS `PROMETHEUS_MULTIPROC_DIR` fourni de l'extérieur.

`prometheus_client` fige son mode (mémoire ou fichiers) à l'import du paquet : la variable par
défaut posée par `gunicorn.conf.py` doit donc exister AVANT tout import de `prometheus_client`
dans le processus maître. Ces tests lancent un vrai gunicorn à trois workers dont l'environnement
ne contient pas la variable (le dossier par défaut suit `TMPDIR`).
"""

import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest
from django.conf import settings

BACKEND = Path(settings.BASE_DIR)
ENV_VAR = "PROMETHEUS_MULTIPROC_DIR"
DEFAULT_DIR_NAME = "boutik-prometheus-multiproc"


def http_get(url: str) -> str:
    with urllib.request.urlopen(url, timeout=5) as response:  # noqa: S310 - http local
        return response.read().decode()


def get_total(body: str) -> float:
    prefix = 'django_http_requests_total_by_method_total{method="GET"} '
    for line in body.splitlines():
        if line.startswith(prefix):
            return float(line.rsplit(" ", 1)[1])
    return 0.0


@pytest.fixture
def default_gunicorn(tmp_path):
    port = _free_port()
    env = {k: v for k, v in os.environ.items() if k.upper() != ENV_VAR}
    env.update(
        TMPDIR=str(tmp_path),
        DJANGO_SETTINGS_MODULE="config.settings.test",
        GUNICORN_WORKERS="3",
        GUNICORN_THREADS="1",
    )
    log = tmp_path / "gunicorn.log"
    process = subprocess.Popen(  # noqa: S603 - interpréteur courant, gunicorn du projet
        [sys.executable, "-m", "gunicorn", "-c", "gunicorn.conf.py", "--bind", f"127.0.0.1:{port}"]
        + ["config.wsgi:application"],
        env=env,
        cwd=BACKEND,
        stdout=log.open("w"),
        stderr=subprocess.STDOUT,
    )
    base = f"http://localhost:{port}"
    try:
        for _ in range(100):
            try:
                http_get(f"{base}/health/live/")
                break
            except OSError:
                time.sleep(0.2)
        else:
            pytest.fail(f"gunicorn n'a pas démarré : {log.read_text()[-1500:]}")
        yield base, tmp_path / DEFAULT_DIR_NAME
    finally:
        process.terminate()
        process.wait(timeout=20)


def _free_port() -> int:
    import socket

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def test_default_directory_makes_workers_write_files_and_metrics_are_not_empty(default_gunicorn):
    base, directory = default_gunicorn
    for _ in range(30):
        http_get(f"{base}/health/live/")
    body = http_get(f"{base}/metrics")
    assert body != "", "/metrics est vide : le mode multiprocess n'est pas actif dans les workers"
    assert get_total(body) >= 31  # 1 sonde de démarrage + 30 requêtes, tous workers confondus
    names = sorted(p.name for p in directory.glob("*.db"))
    assert any(n.startswith("counter_") for n in names), names


def test_default_directory_gives_stable_increasing_readings(default_gunicorn):
    base, _ = default_gunicorn
    readings = []
    for _ in range(8):
        http_get(f"{base}/health/live/")
        readings.append(get_total(http_get(f"{base}/metrics")))
    assert readings == sorted(readings)
    assert len(set(readings)) == len(
        readings
    )  # chaque lecture voit toutes les requêtes précédentes
    assert readings[-1] >= 16


def test_master_does_not_import_prometheus_client_before_setting_the_variable():
    """Chargé seul, le fichier de configuration ne doit pas figer le mode de prometheus_client."""
    code = (
        "import os, runpy, sys;"
        "os.environ.pop('PROMETHEUS_MULTIPROC_DIR', None);"
        "conf = runpy.run_path('gunicorn.conf.py');"
        "from prometheus_client import values;"
        "print(os.environ.get('PROMETHEUS_MULTIPROC_DIR') is not None,"
        " values.ValueClass.__name__ if hasattr(values.ValueClass, '__name__') else 'x',"
        " values.ValueClass.__module__)"
    )
    done = subprocess.run(  # noqa: S603 - interpréteur courant, code de test
        [sys.executable, "-c", code],
        cwd=BACKEND,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout.split()[0] == "True"
    assert "MutexValue" not in done.stdout, done.stdout
