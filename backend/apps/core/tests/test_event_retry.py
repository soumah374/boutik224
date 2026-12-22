"""BE-005-a / M2 : reprise des handlers en échec, isolation, idempotence, rejeu."""

import threading
import uuid
from unittest import mock

import pytest
from django.core.management import call_command
from django.test import override_settings

from apps.core import models, services, tasks
from apps.core.events import clear_handlers, register_handler
from apps.core.models import ProcessedEvent
from apps.core.services import consume_event


@pytest.fixture(autouse=True)
def _clean_registry():
    clear_handlers()
    yield
    clear_handlers()


def _consumer(handler) -> str:
    return f"{handler.__module__}.{handler.__qualname__}"


@pytest.mark.django_db
def test_failing_handler_succeeds_on_a_later_attempt():
    calls = []

    @register_handler("shop.created")
    def flaky(event_id, payload):
        calls.append(event_id)
        if len(calls) < 3:
            raise ConnectionError("indisponible")

    event_id = str(uuid.uuid4())
    tasks.dispatch_event.delay(event_id, "shop.created", {"shop_id": 1}).get()

    assert len(calls) == 3
    assert ProcessedEvent.objects.filter(event_id=event_id).count() == 1
    failed = models.FailedEvent.objects.get(event_id=event_id)
    assert failed.status == models.FailedEvent.Status.RESOLVED
    assert failed.attempts == 2  # deux échecs avant le succès


@pytest.mark.django_db
@override_settings(EVENT_HANDLER_MAX_ATTEMPTS=3)
def test_attempts_are_bounded_and_the_event_is_kept_as_failed():
    calls = []

    @register_handler("shop.created")
    def always_fails(event_id, payload):
        calls.append(1)
        raise RuntimeError("panne durable")

    event_id = str(uuid.uuid4())
    tasks.dispatch_event.delay(event_id, "shop.created", {"shop_id": 7}).get()

    assert len(calls) == 3
    failed = models.FailedEvent.objects.get(event_id=event_id)
    assert failed.status == models.FailedEvent.Status.FAILED
    assert failed.attempts == 3
    assert failed.event_type == "shop.created"
    assert failed.payload == {"shop_id": 7}
    assert failed.consumer.endswith("always_fails")
    assert "RuntimeError" in failed.last_error
    assert not ProcessedEvent.objects.filter(event_id=event_id).exists()


@pytest.mark.django_db
def test_retries_are_scheduled_with_an_increasing_capped_delay():
    @register_handler("shop.created")
    def always_fails(event_id, payload):
        raise RuntimeError("x")

    with (
        override_settings(
            EVENT_HANDLER_MAX_ATTEMPTS=4,
            EVENT_HANDLER_BACKOFF_BASE=10.0,
            EVENT_HANDLER_BACKOFF_MAX=25.0,
        ),
        mock.patch("apps.core.tasks.run_event_handler.apply_async") as scheduled,
    ):
        tasks.dispatch_event(str(uuid.uuid4()), "shop.created", {})
        assert scheduled.call_count == 1
        kwargs = scheduled.call_args.kwargs
        assert kwargs["countdown"] == 10.0
        assert kwargs["queue"] == "events"
        assert kwargs["args"][-1] == 2  # numéro de la prochaine tentative
        assert services.retry_delay(1) == 10.0
        assert services.retry_delay(2) == 20.0
        assert services.retry_delay(3) == 25.0  # plafonné


@pytest.mark.django_db
@override_settings(EVENT_HANDLER_MAX_ATTEMPTS=2)
def test_one_failing_handler_does_not_block_the_other():
    done = []

    @register_handler("shop.created")
    def broken(event_id, payload):
        raise ValueError("boom")

    @register_handler("shop.created")
    def healthy(event_id, payload):
        done.append(event_id)

    event_id = str(uuid.uuid4())
    tasks.dispatch_event.delay(event_id, "shop.created", {}).get()

    assert done == [event_id]
    assert ProcessedEvent.objects.filter(event_id=event_id, consumer__endswith="healthy").exists()
    assert models.FailedEvent.objects.get(event_id=event_id).consumer.endswith("broken")
    assert models.FailedEvent.objects.count() == 1


@pytest.mark.django_db
@override_settings(EVENT_HANDLER_MAX_ATTEMPTS=3)
def test_the_succeeded_handler_is_not_replayed_on_retry():
    ok_calls = []
    state = {"fail": True}

    @register_handler("shop.created")
    def stable(event_id, payload):
        ok_calls.append(1)

    @register_handler("shop.created")
    def flaky(event_id, payload):
        if state["fail"]:
            state["fail"] = False
            raise ValueError("une fois")

    event_id = str(uuid.uuid4())
    tasks.dispatch_event.delay(event_id, "shop.created", {}).get()
    tasks.dispatch_event.delay(event_id, "shop.created", {}).get()  # livraison en double

    assert ok_calls == [1]
    assert ProcessedEvent.objects.filter(event_id=event_id).count() == 2


@pytest.mark.django_db
@override_settings(EVENT_HANDLER_MAX_ATTEMPTS=1)
def test_failed_event_can_be_replayed_manually():
    state = {"fail": True}

    @register_handler("shop.created")
    def flaky(event_id, payload):
        if state["fail"]:
            raise ValueError("panne")

    event_id = str(uuid.uuid4())
    tasks.dispatch_event.delay(event_id, "shop.created", {"k": 1}).get()
    failed = models.FailedEvent.objects.get(event_id=event_id)
    assert failed.status == models.FailedEvent.Status.FAILED

    state["fail"] = False
    services.replay_failed_event(failed)

    failed.refresh_from_db()
    assert failed.status == models.FailedEvent.Status.RESOLVED
    assert ProcessedEvent.objects.filter(event_id=event_id).count() == 1


@pytest.mark.django_db
@override_settings(EVENT_HANDLER_MAX_ATTEMPTS=1)
def test_replay_that_fails_again_stays_failed_and_replayable():
    @register_handler("shop.created")
    def broken(event_id, payload):
        raise ValueError("toujours")

    event_id = str(uuid.uuid4())
    tasks.dispatch_event.delay(event_id, "shop.created", {}).get()
    failed = models.FailedEvent.objects.get(event_id=event_id)
    services.replay_failed_event(failed)
    failed.refresh_from_db()
    assert failed.status == models.FailedEvent.Status.FAILED
    assert failed.attempts == 2


@pytest.mark.django_db
def test_only_failed_events_can_be_replayed():
    failed = models.FailedEvent.objects.create(
        event_id=uuid.uuid4(),
        event_type="shop.created",
        consumer="x.y",
        status=models.FailedEvent.Status.RESOLVED,
    )
    with pytest.raises(ValueError):
        services.replay_failed_event(failed)


@pytest.mark.django_db
@override_settings(EVENT_HANDLER_MAX_ATTEMPTS=1)
def test_replay_command_replays_failed_events(capsys):
    state = {"fail": True}

    @register_handler("shop.created")
    def flaky(event_id, payload):
        if state["fail"]:
            raise ValueError("panne")

    event_id = str(uuid.uuid4())
    tasks.dispatch_event.delay(event_id, "shop.created", {}).get()
    state["fail"] = False

    call_command("replay_failed_events", event_id=event_id)

    assert (
        models.FailedEvent.objects.get(event_id=event_id).status
        == models.FailedEvent.Status.RESOLVED
    )
    assert "1" in capsys.readouterr().out


@pytest.mark.django_db
@override_settings(EVENT_HANDLER_MAX_ATTEMPTS=1)
def test_replay_command_all_ignores_resolved_events(capsys):
    @register_handler("shop.created")
    def ok_then_fail(event_id, payload):
        raise ValueError("x")

    tasks.dispatch_event.delay(str(uuid.uuid4()), "shop.created", {}).get()
    models.FailedEvent.objects.create(
        event_id=uuid.uuid4(),
        event_type="a",
        consumer="c",
        status=models.FailedEvent.Status.RESOLVED,
    )
    with mock.patch("apps.core.services.replay_failed_event") as r:
        call_command("replay_failed_events", all=True)
    assert r.call_count == 1


@pytest.mark.django_db
def test_replay_command_requires_a_target():
    from django.core.management.base import CommandError

    with pytest.raises(CommandError):
        call_command("replay_failed_events")


@pytest.mark.django_db
@override_settings(EVENT_HANDLER_MAX_ATTEMPTS=1)
@pytest.mark.parametrize(
    "event_id",
    [
        "6f1c2d3e-0a4b-4c5d-8e9f-a0b1c2d3e4f5",
        # UUID contenant « 621 » : l'ancien test échouait quand le hasard en produisait un (M5).
        "00000000-0000-4000-8000-000062100000",
    ],
)
def test_stored_error_and_logs_hide_phone_numbers(caplog, event_id):
    @register_handler("sms.requested")
    def leaks(event_id, payload):
        raise ValueError("échec d'envoi vers +224 621 23 45 67 puis 621234567")

    with caplog.at_level("DEBUG"):
        tasks.dispatch_event.delay(event_id, "sms.requested", {}).get()

    error = models.FailedEvent.objects.get().last_error
    # Assertions sur les numéros complets : l'identifiant d'événement peut contenir « 621 ».
    leaked_forms = ["621 23 45 67", "621234567", "+224"]
    for form in leaked_forms:
        assert form not in error
        assert form not in caplog.text
    assert "[PHONE]" in error
    assert "ValueError" in error
    assert event_id in caplog.text  # l'identifiant reste journalisé : il aide au diagnostic


@pytest.mark.django_db
def test_scheduling_failure_marks_the_event_failed_instead_of_losing_it():
    @register_handler("shop.created")
    def broken(event_id, payload):
        raise ValueError("x")

    with mock.patch(
        "apps.core.tasks.run_event_handler.apply_async", side_effect=ConnectionError("broker")
    ):
        tasks.dispatch_event(str(uuid.uuid4()), "shop.created", {})

    assert models.FailedEvent.objects.get().status == models.FailedEvent.Status.FAILED


@pytest.mark.django_db
@override_settings(EVENT_HANDLER_MAX_ATTEMPTS=1)
def test_unknown_handler_on_retry_is_kept_as_failed():
    event_id = str(uuid.uuid4())
    tasks.run_event_handler(event_id, "shop.created", "apps.inconnu.handler", {}, 1)
    failed = models.FailedEvent.objects.get(event_id=event_id)
    assert failed.status == models.FailedEvent.Status.FAILED
    assert "LookupError" in failed.last_error


@pytest.mark.django_db
def test_worker_crash_leaves_nothing_marked_and_redelivery_runs_the_handler():
    calls = []

    def handler(event_id, payload):
        calls.append(1)
        if len(calls) == 1:
            raise SystemExit  # arrêt brutal : ni except Exception ni marquage

    event_id = str(uuid.uuid4())
    with pytest.raises(SystemExit):
        consume_event(event_id, "c", handler, {})
    assert not ProcessedEvent.objects.exists()
    assert consume_event(event_id, "c", handler, {}) is True
    assert len(calls) == 2


@pytest.mark.django_db(transaction=True)
def test_simultaneous_deliveries_run_the_handler_once():
    from django.db import connection

    calls = []
    started = threading.Barrier(2)
    event_id = str(uuid.uuid4())

    def handler(eid, payload):
        calls.append(1)
        threading.Event().wait(0.3)  # laisse l'autre livraison arriver sur la même ligne

    results = []

    def deliver():
        try:
            started.wait(timeout=5)
            results.append(consume_event(event_id, "c", handler, {}))
        finally:
            connection.close()

    threads = [threading.Thread(target=deliver) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=15)

    assert sorted(results) == [False, True]
    assert len(calls) == 1
    assert ProcessedEvent.objects.filter(event_id=event_id).count() == 1


@pytest.mark.django_db
@override_settings(EVENT_HANDLER_MAX_ATTEMPTS=1)
def test_admin_lists_failures_read_only_and_replays_them(client):
    from django.urls import reverse

    from apps.accounts.models import User

    state = {"fail": True}

    @register_handler("shop.created")
    def flaky(event_id, payload):
        if state["fail"]:
            raise ValueError("panne")

    event_id = str(uuid.uuid4())
    tasks.dispatch_event(event_id, "shop.created", {})
    failed = models.FailedEvent.objects.get(event_id=event_id)
    assert str(failed).endswith("(failed)")

    client.force_login(User.objects.create_superuser("+224622000009", password="x-test-password-1"))
    url = reverse("admin:core_failedevent_changelist")
    assert client.get(url).status_code == 200
    assert client.get(reverse("admin:core_failedevent_add")).status_code == 403
    state["fail"] = False
    response = client.post(url, {"action": "replay", "_selected_action": [failed.pk]}, follow=True)
    assert response.status_code == 200
    failed.refresh_from_db()
    assert failed.status == models.FailedEvent.Status.RESOLVED


@pytest.mark.django_db
def test_admin_forbids_deleting_failures():
    from django.contrib import admin
    from django.test import RequestFactory

    request = RequestFactory().get("/")
    assert not admin.site._registry[models.FailedEvent].has_delete_permission(request)
