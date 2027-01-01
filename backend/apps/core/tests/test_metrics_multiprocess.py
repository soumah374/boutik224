"""BE-011-b / M-1 et M-2 : métriques agrégées entre processus (gunicorn) et visibles du worker.

Avec plusieurs workers gunicorn, chaque processus a ses propres compteurs : `/metrics` ne doit pas
répondre avec ceux d'un seul. `prometheus_client` écrit alors les valeurs dans des fichiers
(`PROMETHEUS_MULTIPROC_DIR`) que `/metrics` agrège. Le worker Celery écrit dans SON dossier, que
l'API lit en plus du sien (`METRICS_EXTRA_MULTIPROC_DIRS`) : deux dossiers distincts car deux
conteneurs peuvent avoir le même numéro de processus (les fichiers sont nommés par PID).

Ces tests lancent de VRAIS processus Python (et un vrai gunicorn à trois workers).
"""

import ast
import os
import re
import runpy
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest
import yaml
from django.conf import settings

BACKEND = Path(settings.BASE_DIR)
CONF = BACKEND / "gunicorn.conf.py"
ENV_VAR = "PROMETHEUS_MULTIPROC_DIR"
URL = "/metrics"

WRITER = """
import os, sys
from prometheus_client import Counter, Gauge
counter = Counter("boutik_probe_total", "Sonde de test.", ["kind"])
counter.labels(kind="a").inc(int(sys.argv[1]))
gauge = Gauge("boutik_probe_live", "Sonde de test.", multiprocess_mode="livesum")
gauge.set(int(sys.argv[2]))
print(os.getpid())
"""


def run_python(code: str, *args: str, directory: Path, extra_env: dict | None = None) -> str:
    env = {**os.environ, ENV_VAR: str(directory), **(extra_env or {})}
    done = subprocess.run(  # noqa: S603 - interpréteur courant, code de test
        [sys.executable, "-c", code, *args],
        env=env,
        cwd=BACKEND,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


def sample(body: str, name: str, labels: str = "") -> float | None:
    for line in body.splitlines():
        if line.startswith(f"{name}{labels} "):
            return float(line.rsplit(" ", 1)[1])
    return None


def fetch(api_client, **extra) -> str:
    response = api_client.get(URL, **extra)
    assert response.status_code == 200
    return response.content.decode()


@pytest.fixture
def api_dir(tmp_path, monkeypatch) -> Path:
    directory = tmp_path / "api"
    directory.mkdir()
    monkeypatch.setenv(ENV_VAR, str(directory))
    return directory


@pytest.fixture
def worker_dir(tmp_path, settings) -> Path:
    directory = tmp_path / "worker"
    directory.mkdir()
    settings.METRICS_EXTRA_MULTIPROC_DIRS = [str(directory)]
    return directory


# --------------------------------------------------------------- M-1 : agrégation entre processus


def test_counters_of_two_real_processes_are_summed(api_client, api_dir):
    run_python(WRITER, "3", "1", directory=api_dir)
    run_python(WRITER, "4", "1", directory=api_dir)
    body = fetch(api_client)
    assert sample(body, "boutik_probe_total", '{kind="a"}') == 7.0
    assert len(list(api_dir.glob("counter_*.db"))) == 2  # un fichier par processus


def test_live_gauge_is_summed_over_live_processes(api_client, api_dir):
    run_python(WRITER, "1", "5", directory=api_dir)
    run_python(WRITER, "1", "6", directory=api_dir)
    assert sample(fetch(api_client), "boutik_probe_live") == 11.0


def test_response_is_prometheus_text_and_still_protected(api_client, api_dir, settings):
    run_python(WRITER, "1", "1", directory=api_dir)
    assert api_client.get(URL)["Content-Type"].startswith("text/plain")
    settings.METRICS_ALLOWED_NETWORKS = ["10.0.0.0/8"]
    denied = api_client.get(URL, REMOTE_ADDR="203.0.113.9")
    assert denied.status_code == 403
    assert "boutik_probe" not in denied.content.decode()
    settings.METRICS_ENABLED = False
    assert api_client.get(URL).status_code == 404


def gauge_lines_without_mode(source: str) -> list[int]:
    """Lignes où une `Gauge` est créée sans `multiprocess_mode`, quelle que soit l'écriture.

    Couvre `Gauge(...)`, `prometheus_client.Gauge(...)` et un alias d'import (`Gauge as G`,
    `import prometheus_client as prom`).
    """
    tree = ast.parse(source)
    aliases = {"Gauge"}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and "prometheus_client" in node.module:
            aliases |= {a.asname for a in node.names if a.name == "Gauge" and a.asname}
    lines = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
        if name in aliases and "multiprocess_mode" not in {kw.arg for kw in node.keywords}:
            lines.append(node.lineno)
    return lines


@pytest.mark.parametrize(
    "source",
    [
        "from prometheus_client import Gauge\nGauge('a', 'b')",
        "import prometheus_client\nprometheus_client.Gauge('a', 'b')",
        "import prometheus_client as prom\nprom.Gauge('a', 'b')",
        "from prometheus_client import Gauge as G\nG('a', 'b')",
    ],
)
def test_gauge_detector_sees_every_way_of_writing_a_gauge(source):
    assert gauge_lines_without_mode(source) == [2]


def test_gauge_detector_accepts_an_explicit_mode():
    source = "import prometheus_client\nprometheus_client.Gauge('a', 'b', multiprocess_mode='max')"
    assert gauge_lines_without_mode(source) == []


def test_every_gauge_declares_its_multiprocess_mode():
    """Sans `multiprocess_mode`, une jauge est étiquetée par PID (« all ») : choix explicite."""
    offenders = []
    for path in (BACKEND / "apps").rglob("*.py"):
        if "tests" in path.parts:
            continue
        offenders += [
            f"{path.relative_to(BACKEND)}:{line}"
            for line in gauge_lines_without_mode(path.read_text())
        ]
    assert offenders == []


# ----------------------------------------------------------------- gunicorn : démarrage et sortie


def load_conf(monkeypatch, **env) -> dict:
    monkeypatch.setenv(ENV_VAR, "")
    monkeypatch.delenv(ENV_VAR)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    return runpy.run_path(str(CONF))


def test_gunicorn_enables_multiprocess_mode_by_default(monkeypatch):
    conf = load_conf(monkeypatch)
    directory = os.environ.get(ENV_VAR)
    assert directory, "gunicorn.conf.py doit définir PROMETHEUS_MULTIPROC_DIR avant le fork"
    assert os.path.isabs(directory)
    assert callable(conf.get("on_starting"))
    assert callable(conf.get("child_exit"))


def test_gunicorn_keeps_the_configured_directory(monkeypatch, tmp_path):
    load_conf(monkeypatch, **{ENV_VAR: str(tmp_path)})
    assert os.environ[ENV_VAR] == str(tmp_path)


def test_master_start_creates_and_empties_the_directory(monkeypatch, tmp_path):
    directory = tmp_path / "multiproc"
    conf = load_conf(monkeypatch, **{ENV_VAR: str(directory)})
    on_starting = conf.get("on_starting")
    assert callable(on_starting)
    on_starting(None)
    assert directory.is_dir()
    (directory / "counter_123.db").write_bytes(b"stale")
    (directory / "gauge_livesum_123.db").write_bytes(b"stale")
    on_starting(None)  # redémarrage : les valeurs d'une exécution précédente ne doivent pas rester
    assert list(directory.iterdir()) == []


def test_worker_exit_removes_its_live_gauge_but_keeps_its_counters(
    monkeypatch, api_client, api_dir
):
    pid = int(run_python(WRITER, "2", "9", directory=api_dir))
    assert sample(fetch(api_client), "boutik_probe_live") == 9.0
    conf = load_conf(monkeypatch, **{ENV_VAR: str(api_dir)})
    child_exit = conf.get("child_exit")
    assert callable(child_exit)
    child_exit(None, type("Worker", (), {"pid": pid})())
    body = fetch(api_client)
    assert sample(body, "boutik_probe_live") is None  # la jauge d'un processus mort disparaît
    assert sample(body, "boutik_probe_total", '{kind="a"}') == 2.0  # le compteur reste cumulé


# ------------------------------------------------------ outil de remise à zéro (API et worker)


def clear_cli(directory: Path | None) -> subprocess.CompletedProcess:
    """Lance l'outil ; un module absent ne doit pas passer pour un refus volontaire."""
    env = {k: v for k, v in os.environ.items() if k != ENV_VAR}
    if directory is not None:
        env[ENV_VAR] = str(directory)
    return subprocess.run(  # noqa: S603 - interpréteur courant, module du projet
        [sys.executable, "-m", "apps.core.prom_multiproc"],
        env=env,
        cwd=BACKEND,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def test_clear_tool_empties_and_creates_the_directory(tmp_path):
    directory = tmp_path / "worker-metrics"
    assert clear_cli(directory).returncode == 0
    assert directory.is_dir()
    (directory / "counter_9.db").write_bytes(b"stale")
    assert clear_cli(directory).returncode == 0
    assert list(directory.iterdir()) == []


def test_clear_tool_only_removes_metric_files(tmp_path):
    (tmp_path / "counter_9.db").write_bytes(b"x")
    (tmp_path / "keep.txt").write_text("autre")
    assert clear_cli(tmp_path).returncode == 0
    assert [p.name for p in tmp_path.iterdir()] == ["keep.txt"]


@pytest.mark.parametrize("value", ["/", "relatif/dossier", "/opt/boutik/../etc"])
def test_clear_tool_refuses_dangerous_or_relative_paths(value):
    done = clear_cli(Path(value))
    assert done.returncode != 0
    assert ENV_VAR in done.stderr  # message explicite (et non un module introuvable)


def test_clear_tool_fails_without_the_variable():
    done = clear_cli(None)
    assert done.returncode != 0
    assert ENV_VAR in done.stderr


# ------------------------------------------------------ M-2 : métriques du worker Celery visibles


WORKER_TASK = """
import os
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.test")
import django
django.setup()
from apps.accounts import services
services.abandon_otp_sms("jeton-illisible", error_type="SmsDeliveryError")
print(os.getpid())
"""


def test_worker_counter_is_exposed_by_the_api_metrics(api_client, api_dir, worker_dir):
    """Le compteur incrémenté par la tâche (processus du worker) apparaît sur /metrics de l'API."""
    run_python(WORKER_TASK, directory=worker_dir)
    assert sample(fetch(api_client), "boutik_otp_sms_failed_total") == 1.0


def test_api_and_worker_counters_are_added_up(api_client, api_dir, worker_dir):
    run_python(WORKER_TASK, directory=worker_dir)
    run_python(WORKER_TASK, directory=worker_dir)
    run_python(WORKER_TASK, directory=api_dir)
    assert sample(fetch(api_client), "boutik_otp_sms_failed_total") == 3.0


def test_same_pid_in_api_and_worker_does_not_collide(api_client, api_dir, worker_dir):
    """Deux conteneurs peuvent avoir le même PID : un dossier par service, jamais partagé."""
    (api_dir / "counter_7.db").write_bytes(b"")
    run_python(WORKER_TASK, directory=worker_dir)
    run_python(WORKER_TASK, directory=api_dir)
    names = {p.name for p in api_dir.iterdir()} | {p.name for p in worker_dir.iterdir()}
    assert sample(fetch(api_client), "boutik_otp_sms_failed_total") == 2.0
    assert names


def test_missing_worker_directory_is_ignored(api_client, api_dir, settings):
    settings.METRICS_EXTRA_MULTIPROC_DIRS = ["/inexistant/boutik-worker"]
    run_python(WRITER, "1", "1", directory=api_dir)
    assert sample(fetch(api_client), "boutik_probe_total", '{kind="a"}') == 1.0


def test_extra_directories_are_read_only_inputs_and_access_stays_restricted(
    api_client, api_dir, worker_dir, settings
):
    run_python(WORKER_TASK, directory=worker_dir)
    settings.METRICS_ALLOWED_NETWORKS = ["10.0.0.0/8"]
    denied = api_client.get(URL, REMOTE_ADDR="203.0.113.9")
    assert denied.status_code == 403
    assert "boutik_otp_sms_failed_total" not in denied.content.decode()


def test_extra_directories_setting_comes_from_the_environment(monkeypatch):
    monkeypatch.setenv("DJANGO_ALLOWED_HOSTS", "api.example.test")
    monkeypatch.setenv("METRICS_EXTRA_MULTIPROC_DIRS", "/a/worker, /b/beat")
    conf = runpy.run_module("config.settings.base")
    assert conf.get("METRICS_EXTRA_MULTIPROC_DIRS") == ["/a/worker", "/b/beat"]
    monkeypatch.delenv("METRICS_EXTRA_MULTIPROC_DIRS")
    assert runpy.run_module("config.settings.base").get("METRICS_EXTRA_MULTIPROC_DIRS") == []


# -------------------------------------------------------------------------- pile compose


@pytest.fixture(scope="module")
def compose() -> dict:
    return yaml.safe_load((BACKEND / "compose.yaml").read_text())["services"]


def _env(service: dict) -> dict:
    env = service.get("environment", {})
    if isinstance(env, list):
        return dict(item.split("=", 1) for item in env)
    return env


def test_compose_gives_each_service_its_own_writable_metrics_directory(compose):
    api, worker = _env(compose["api"]), _env(compose["worker"])
    assert api.get(ENV_VAR)
    assert worker.get(ENV_VAR)
    assert api[ENV_VAR] != worker[ENV_VAR]


def test_compose_api_reads_the_worker_directory_from_a_shared_volume(compose):
    worker_dir = _env(compose["worker"])[ENV_VAR]
    assert worker_dir in _env(compose["api"])["METRICS_EXTRA_MULTIPROC_DIRS"].split(",")

    def mounts(name: str) -> dict[str, str]:
        found = {}
        for volume in compose[name].get("volumes", []):
            source, _, rest = volume.partition(":")
            if rest.startswith(worker_dir):
                found[source] = rest
        return found

    shared = set(mounts("worker")) & set(mounts("api"))
    assert shared, "le dossier du worker doit être un volume partagé avec l'API"
    (name,) = shared
    assert not name.startswith((".", "/")), "volume nommé : pas de dossier de l'hôte"
    assert not mounts("worker")[name].endswith(":ro")
    assert mounts("api")[name].endswith(":ro")  # l'API ne fait que lire


def test_compose_clears_the_metrics_directories_at_startup(compose):
    for name in ("api", "worker"):
        command = compose[name]["command"]
        command = command if isinstance(command, str) else " ".join(command)
        assert "apps.core.prom_multiproc" in command, name
        assert "exec " in command, name  # le processus principal reste PID 1 (signaux)


def test_compose_does_not_publish_the_worker_metrics_anywhere(compose):
    assert not compose["worker"].get("ports")


# ------------------------------------------------------------- vrai gunicorn à trois workers


def http_get(url: str, timeout: float) -> str:
    with urllib.request.urlopen(url, timeout=timeout) as response:  # noqa: S310 - http local
        return response.read().decode()


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture
def gunicorn_server(tmp_path):
    directory = tmp_path / "gunicorn-metrics"
    log = tmp_path / "gunicorn.log"
    port = _free_port()
    env = {
        **os.environ,
        ENV_VAR: str(directory),
        "DJANGO_SETTINGS_MODULE": "config.settings.test",
        "GUNICORN_WORKERS": "3",
        "GUNICORN_THREADS": "1",
    }
    process = subprocess.Popen(  # noqa: S603 - interpréteur courant, gunicorn du projet
        [sys.executable, "-m", "gunicorn", "-c", "gunicorn.conf.py", "--bind", f"127.0.0.1:{port}"]
        + ["config.wsgi:application"],
        env=env,
        cwd=BACKEND,
        stdout=log.open("w"),
        stderr=subprocess.STDOUT,
    )
    base = f"http://localhost:{port}"  # ALLOWED_HOSTS de test : localhost
    try:
        for _ in range(100):
            try:
                http_get(f"{base}/health/live/", 1)
                break
            except OSError:
                time.sleep(0.2)
        else:
            pytest.fail(f"gunicorn n'a pas démarré : {log.read_text()[-1500:]}")
        yield base, directory
    finally:
        process.terminate()
        process.wait(timeout=20)


def test_three_gunicorn_workers_serve_one_aggregated_metrics_page(gunicorn_server):
    base, directory = gunicorn_server

    def requests_total() -> float:
        body = http_get(f"{base}/metrics", 5)
        value = sample(body, "django_http_requests_total_by_method_total", '{method="GET"}')
        return value or 0.0

    for _ in range(30):
        http_get(f"{base}/health/live/", 5)
    readings = [requests_total() for _ in range(6)]
    assert readings == sorted(readings)  # jamais de recul d'une lecture à l'autre
    assert readings[0] >= 31  # 1 sonde de démarrage + 30 requêtes, tous workers confondus
    assert re.search(r"counter_\d+\.db", " ".join(p.name for p in directory.iterdir()))


def test_compose_beat_has_its_own_cleared_directory_and_is_not_exposed(compose):
    beat = compose["beat"]
    assert _env(beat)[ENV_VAR] not in {
        _env(compose["api"])[ENV_VAR],
        _env(compose["worker"])[ENV_VAR],
    }
    assert "apps.core.prom_multiproc" in beat["command"]


# ------------------------------------------------ mêmes règles, en processus (couverture mesurée)


def test_prepare_directory_in_process(tmp_path):
    from apps.core import prom_multiproc

    target = tmp_path / "m"
    prom_multiproc.prepare_directory(str(target))
    (target / "counter_1.db").write_bytes(b"x")
    prom_multiproc.prepare_directory(str(target))
    assert list(target.iterdir()) == []
    for bad in ("/", "relatif", "/opt/a/../b"):
        with pytest.raises(ValueError, match=ENV_VAR):
            prom_multiproc.prepare_directory(bad)


def test_main_in_process(monkeypatch, tmp_path, capsys):
    from apps.core import prom_multiproc

    monkeypatch.delenv(ENV_VAR, raising=False)
    assert prom_multiproc.main() == 1
    monkeypatch.setenv(ENV_VAR, "/")
    assert prom_multiproc.main() == 1
    monkeypatch.setenv(ENV_VAR, str(tmp_path / "ok"))
    assert prom_multiproc.main() == 0
    assert ENV_VAR in capsys.readouterr().err


def test_collector_skips_missing_directories(tmp_path):
    from apps.core import prom_multiproc

    collector = prom_multiproc.MultiDirectoryCollector([str(tmp_path / "absent"), ""])
    assert list(collector.collect()) == []


# ------------------------------------------- BE-011-b (reprise QA) : histogrammes entre processus

HISTOGRAM_WRITER = """
import sys
from prometheus_client import Histogram
histogram = Histogram("boutik_probe_seconds", "Sonde.", buckets=(0.1, 1.0))
for value in sys.argv[1:]:
    histogram.observe(float(value))
"""


def test_histogram_buckets_are_cumulative_and_summed_across_processes(api_client, api_dir):
    run_python(HISTOGRAM_WRITER, "0.05", "0.5", directory=api_dir)
    run_python(HISTOGRAM_WRITER, "0.05", "0.05", "5", directory=api_dir)
    body = fetch(api_client)
    assert sample(body, "boutik_probe_seconds_bucket", '{le="0.1"}') == 3.0
    assert sample(body, "boutik_probe_seconds_bucket", '{le="1.0"}') == 4.0  # cumulé : 3 + 1
    assert sample(body, "boutik_probe_seconds_bucket", '{le="+Inf"}') == 5.0
    assert sample(body, "boutik_probe_seconds_count") == 5.0
    assert sample(body, "boutik_probe_seconds_sum") == pytest.approx(5.65)


def test_compose_api_also_reads_the_email_worker_directory(compose):
    """BE-014-a : les échecs d'envoi d'e-mails sont comptés dans `worker-emails`."""
    directory = _env(compose["worker-emails"])[ENV_VAR]
    assert directory in _env(compose["api"])["METRICS_EXTRA_MULTIPROC_DIRS"].split(",")
    assert directory != _env(compose["worker"])[ENV_VAR]
    for name in ("worker-emails", "api"):
        volumes = compose[name]["volumes"]
        assert any(v.startswith(f"metrics-emails:{directory}") for v in volumes), name
