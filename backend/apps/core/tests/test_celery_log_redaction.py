"""Les arguments et le résultat des tâches Celery ne sortent jamais dans les logs (BE-005-b, M4).

Un vrai worker (broker en mémoire) exécute des tâches dont les arguments portent un nom, une
adresse, un téléphone et un jeton ; on lit ce que le handler « console » réel écrit pour les
logs de réception, de succès, d'échec et de retry de Celery.
"""

import logging

import pytest
from celery import Celery, current_app
from celery.contrib.testing.worker import start_worker

from .log_helpers import console_capture, json_lines

NAME = "Mamadou Diallo"
ADDRESS = "Rue 12 Kaloum"
TOKEN = "tok-secret-9f8e7d"  # noqa: S105 - valeur factice
# Assez long pour ne pas se trouver par hasard dans un identifiant de tâche ou une durée.
SENSITIVE = [NAME, ADDRESS, "621 23", "6212345", TOKEN]
LOGGERS = ("celery.worker.strategy", "celery.app.trace")


# Application dédiée au test : broker et résultats en mémoire, sans toucher à la configuration
# (ni aux connexions déjà établies) de l'application du projet.
app = Celery("be005b-logs", broker="memory://", backend="cache+memory://", set_as_current=False)
app.conf.update(
    task_default_queue="be005b",
    broker_connection_retry_on_startup=True,
    worker_hijack_root_logger=False,  # comme la configuration du projet
)


@app.task(name="tests.celery_logs.ok")
def _ok(payload, note=None):
    return {"echo": NAME, "address": ADDRESS}


@app.task(name="tests.celery_logs.boom")
def _boom(payload, note=None):
    raise ValueError("échec")


@app.task(bind=True, name="tests.celery_logs.retry", max_retries=1)
def _retrying(self, payload, note=None):
    raise self.retry(exc=ValueError("réessai"), countdown=0)


@pytest.fixture
def worker_logs():
    streams = [console_capture(name)[1] for name in LOGGERS]
    # start_worker fait de l'application de test l'application courante et par défaut : on
    # restaure celle du projet, sinon les autres tests perdent le mode « eager ».
    project_app = current_app._get_current_object()  # noqa: SLF001
    root = logging.getLogger()
    root_state = (list(root.handlers), root.level)
    with start_worker(
        app,
        perform_ping_check=False,
        pool="solo",
        loglevel=logging.INFO,
        shutdown_timeout=30,
        queues="be005b",
    ):
        yield streams
    project_app.set_current()
    project_app.set_default()
    root.handlers[:], root.level = root_state[0], root_state[1]
    for name in LOGGERS:
        logging.getLogger(name).handlers = []
        logging.getLogger(name).propagate = True


def _all_output(streams) -> str:
    return "\n".join(s.getvalue() for s in streams)


def _run(task, worker_logs, **kwargs):
    payload = {"phone": "+224 621 23 45 67", "name": NAME, "address": ADDRESS, "token": TOKEN}
    result = task.apply_async(args=[payload], kwargs={"note": f"{NAME} {ADDRESS}"}, **kwargs)
    return result


def _assert_no_leak(streams):
    output = _all_output(streams)
    assert output, "aucun log Celery capturé : le test ne vérifie rien"
    for secret in SENSITIVE:
        assert secret not in output, f"{secret!r} apparaît dans les logs Celery"
    for stream in streams:
        json_lines(stream)  # toujours du JSON valide


@pytest.mark.django_db(transaction=True)
def test_received_and_succeeded_logs_hide_task_arguments_and_result(worker_logs):
    _run(_ok, worker_logs).get(timeout=20)
    output = _all_output(worker_logs)
    assert "received" in output
    assert "succeeded" in output
    _assert_no_leak(worker_logs)


@pytest.mark.django_db(transaction=True)
def test_failure_logs_hide_task_arguments(worker_logs):
    with pytest.raises(ValueError):
        _run(_boom, worker_logs).get(timeout=20)
    assert "raised unexpected" in _all_output(worker_logs)
    _assert_no_leak(worker_logs)


@pytest.mark.django_db(transaction=True)
def test_retry_logs_hide_task_arguments(worker_logs):
    with pytest.raises(ValueError):
        _run(_retrying, worker_logs).get(timeout=20)
    assert "retry" in _all_output(worker_logs)
    _assert_no_leak(worker_logs)


def test_task_identity_stays_in_logs(worker_logs):
    """Le masquage ne doit pas rendre les logs inutilisables : nom et id de tâche restent."""
    result = _run(_ok, worker_logs)
    result.get(timeout=20)
    output = _all_output(worker_logs)
    assert "tests.celery_logs.ok" in output
    assert result.id in output
