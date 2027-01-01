"""BE-005-a / M1 : files, beat, broker de la pile d'exécution et import des handlers."""

import re
import sys
from pathlib import Path

import pytest
import yaml
from django.conf import settings

COMPOSE = Path(settings.BASE_DIR) / "compose.yaml"


@pytest.fixture(scope="module")
def compose() -> dict:
    return yaml.safe_load(COMPOSE.read_text())


def test_worker_consumes_default_and_events_queues(compose):
    command = compose["services"]["worker"]["command"]
    command = " ".join(command) if isinstance(command, list) else command
    assert "-Q default,events" in command


def test_beat_service_runs_celery_beat(compose):
    command = compose["services"]["beat"]["command"]
    command = " ".join(command) if isinstance(command, list) else command
    assert "celery -A config beat" in command


def test_rabbitmq_is_pinned_and_healthchecked_and_is_the_broker(compose):
    rabbit = compose["services"]["rabbitmq"]
    assert ":" in rabbit["image"] and not rabbit["image"].endswith(":latest")
    assert "healthcheck" in rabbit
    for name in ("api", "worker", "beat"):
        service = compose["services"][name]
        env = service.get("environment") or {}
        if name == "api":
            broker = env["CELERY_BROKER_URL"]
        else:
            broker = compose["services"]["api"]["environment"]["CELERY_BROKER_URL"]
        assert broker.startswith("amqp://")
        assert service["depends_on"]["rabbitmq"]["condition"] == "service_healthy"


def test_celery_declares_its_queues():
    names = {queue.name for queue in settings.CELERY_TASK_QUEUES}
    assert settings.OUTBOX_EVENTS_QUEUE == "events"
    assert names == {"default", "events", "notifications", "emails"}  # emails : BE-014-a


def _consumed_queues(service: dict) -> set[str]:
    command = service.get("command") or ""
    command = " ".join(command) if isinstance(command, list) else command
    if "celery" not in command or " worker " not in command:
        return set()
    return set(re.findall(r"-Q[ =]?([\w,-]+)", command)[-1].split(","))


def test_every_declared_queue_is_consumed_by_a_compose_service(compose):
    consumed = set().union(*(_consumed_queues(s) for s in compose["services"].values()))

    assert {queue.name for queue in settings.CELERY_TASK_QUEUES} <= consumed


def test_notifications_have_their_own_worker(compose):
    # Une panne FCM ne doit occuper aucun des processus qui envoient les SMS de connexion.
    queues = {name: _consumed_queues(s) for name, s in compose["services"].items()}

    assert [q for q in queues.values() if "notifications" in q] == [{"notifications"}]


@pytest.mark.parametrize(
    "task, queue",
    [
        ("apps.core.notifications.tasks.deliver_notification", "notifications"),
        ("apps.accounts.tasks.send_otp_sms", "default"),
        ("apps.core.notifications.tasks.resume_notifications", "default"),
    ],
)
def test_only_the_slow_notification_sends_leave_the_default_queue(task, queue):
    from config.celery import app

    route = app.amqp.router.route({}, task)

    assert getattr(route.get("queue"), "name", "default") == queue


def test_beat_schedules_the_outbox_relay():
    entry = settings.CELERY_BEAT_SCHEDULE["outbox-relay"]
    assert entry["task"] == "apps.core.tasks.relay_outbox"


def test_event_retry_settings_have_safe_defaults():
    assert settings.EVENT_HANDLER_MAX_ATTEMPTS >= 2
    assert settings.EVENT_HANDLER_BACKOFF_BASE > 0
    assert settings.EVENT_HANDLER_BACKOFF_MAX >= settings.EVENT_HANDLER_BACKOFF_BASE


def test_handler_modules_of_apps_are_imported(tmp_path, monkeypatch):
    from config.celery import import_event_handlers

    package = tmp_path / "fakeapp_be005a"
    package.mkdir()
    (package / "__init__.py").write_text("")
    (package / "handlers.py").write_text(
        "from apps.core.events import register_handler\n"
        "@register_handler('fake.event')\n"
        "def on_fake(event_id, payload):\n"
        "    pass\n"
    )
    (tmp_path / "noapp_be005a").mkdir()
    (tmp_path / "noapp_be005a" / "__init__.py").write_text("")
    monkeypatch.syspath_prepend(str(tmp_path))
    from apps.core.events import clear_handlers, handlers_for

    clear_handlers()
    try:
        imported = import_event_handlers(["fakeapp_be005a", "noapp_be005a"])
        assert imported == ["fakeapp_be005a.handlers"]
        assert [h.__name__ for h in handlers_for("fake.event")] == ["on_fake"]
    finally:
        clear_handlers()
        sys.modules.pop("fakeapp_be005a.handlers", None)


def test_handler_import_does_not_hide_a_broken_handler_module(tmp_path, monkeypatch):
    from config.celery import import_event_handlers

    package = tmp_path / "brokenapp_be005a"
    package.mkdir()
    (package / "__init__.py").write_text("")
    (package / "handlers.py").write_text("import module_inexistant_be005a\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    with pytest.raises(ModuleNotFoundError):
        import_event_handlers(["brokenapp_be005a"])


def test_worker_signal_imports_the_handlers_of_installed_apps(monkeypatch):
    import config.celery as celery_module

    seen = []
    monkeypatch.setattr(
        celery_module, "import_event_handlers", lambda names: seen.extend(names) or []
    )
    celery_module._import_handlers_in_worker()
    assert "apps.core" in seen


def test_each_queue_has_its_own_exchange_and_routing_key():
    # Sans exchange explicite, la file `events` serait liée à l'exchange `default` avec la clé
    # `default` : chaque message de `default` serait aussi copié dans `events`.
    for queue in settings.CELERY_TASK_QUEUES:
        assert queue.exchange.name == queue.name
        assert queue.routing_key == queue.name


def test_worker_signal_ignores_third_party_packages(monkeypatch):
    import config.celery as celery_module

    seen = []
    monkeypatch.setattr(
        celery_module, "import_event_handlers", lambda names: seen.extend(names) or []
    )
    celery_module._import_handlers_in_worker()
    assert seen
    assert all(name.startswith("apps.") for name in seen)


def test_rabbitmq_messages_survive_a_container_recreation(compose):
    # RabbitMQ range ses données sous le nom d'hôte : volume ET nom d'hôte fixe sont nécessaires.
    rabbit = compose["services"]["rabbitmq"]
    assert rabbit["hostname"]
    volume = next(v for v in rabbit["volumes"] if v.endswith(":/var/lib/rabbitmq"))
    assert volume.split(":")[0] in compose["volumes"]
