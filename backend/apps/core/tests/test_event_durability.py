"""BE-005-a (reprise après QA) : aucun événement perdu en silence, rejeu sûr.

B1 : perte du processus du worker ; B2 : panne d'infrastructure autour des handlers ;
M1 : droits de l'action « Rejouer » ; M2 : `retrying` jamais bloqué ; M3 : rejeu concurrent.
"""

import threading
import uuid
from contextlib import contextmanager
from datetime import timedelta
from io import StringIO
from unittest import mock

import pytest
from celery.exceptions import Reject
from django.conf import settings
from django.core.management import CommandError, call_command
from django.db import OperationalError
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from apps.core import models, services, tasks
from apps.core.events import clear_handlers, register_handler
from apps.core.models import FailedEvent, ProcessedEvent

SCHEDULE = "apps.core.tasks.run_event_handler.apply_async"


@pytest.fixture(autouse=True)
def _clean_registry():
    clear_handlers()
    yield
    clear_handlers()


@contextmanager
def _redelivered(task):
    """Exécute la tâche comme le ferait le worker pour un message redélivré par le broker."""
    task.push_request(delivery_info={"redelivered": True})
    try:
        yield task.run
    finally:
        task.pop_request()


def _failed(status=FailedEvent.Status.FAILED, **kwargs) -> FailedEvent:
    defaults = {"event_type": "shop.created", "consumer": "x.y", "payload": {"k": 1}}
    return FailedEvent.objects.create(
        event_id=uuid.uuid4(), status=status, **{**defaults, **kwargs}
    )


# --- B1 : perte d'un processus fils -------------------------------------------------------------


def test_message_is_requeued_when_the_worker_process_is_lost():
    assert settings.CELERY_TASK_ACKS_LATE is True
    assert settings.CELERY_TASK_REJECT_ON_WORKER_LOST is True
    for task in (tasks.dispatch_event, tasks.run_event_handler):
        assert task.acks_late is True
        assert task.reject_on_worker_lost is True


@pytest.mark.django_db
def test_redelivered_event_is_executed_and_leaves_a_resolved_trace():
    calls = []

    @register_handler("shop.created")
    def handler(event_id, payload):
        calls.append(event_id)

    event_id = str(uuid.uuid4())
    with _redelivered(tasks.dispatch_event) as run:
        run(event_id, "shop.created", {})

    assert calls == [event_id]
    failed = FailedEvent.objects.get(event_id=event_id)
    assert failed.status == FailedEvent.Status.RESOLVED
    assert failed.lost_deliveries == 1


@pytest.mark.django_db
def test_redelivery_of_a_processed_event_records_nothing():
    @register_handler("shop.created")
    def handler(event_id, payload):
        pass

    event_id = str(uuid.uuid4())
    tasks.dispatch_event(event_id, "shop.created", {})
    with _redelivered(tasks.dispatch_event) as run:
        run(event_id, "shop.created", {})

    assert not FailedEvent.objects.exists()


@pytest.mark.django_db
@override_settings(EVENT_HANDLER_MAX_ATTEMPTS=3)
def test_handler_that_keeps_killing_the_worker_is_stopped_and_the_others_still_run():
    killer_calls, healthy_calls = [], []

    @register_handler("shop.created")
    def killer(event_id, payload):
        killer_calls.append(1)
        raise SystemExit  # processus perdu : le message sera redélivré

    @register_handler("shop.created")
    def healthy(event_id, payload):
        healthy_calls.append(1)

    event_id = str(uuid.uuid4())
    with pytest.raises(SystemExit):
        tasks.dispatch_event(event_id, "shop.created", {"k": 1})
    for _ in range(2):
        with _redelivered(tasks.dispatch_event) as run, pytest.raises(SystemExit):
            run(event_id, "shop.created", {"k": 1})
    with _redelivered(tasks.dispatch_event) as run:
        run(event_id, "shop.created", {"k": 1})

    assert len(killer_calls) == 3  # EVENT_HANDLER_MAX_ATTEMPTS, jamais une boucle sans fin
    assert healthy_calls == [1]
    failed = FailedEvent.objects.get(event_id=event_id, consumer__endswith="killer")
    assert failed.status == FailedEvent.Status.FAILED
    assert failed.payload == {"k": 1}
    assert "WorkerLost" in failed.last_error


@pytest.mark.django_db
@override_settings(EVENT_HANDLER_MAX_ATTEMPTS=1)
def test_redelivered_retry_is_bounded_and_replay_resets_the_count():
    calls = []

    @register_handler("shop.created")
    def handler(event_id, payload):
        calls.append(1)

    failed = _failed(
        FailedEvent.Status.RETRYING, consumer=services.consumer_name(handler), attempts=1
    )
    args = (str(failed.event_id), "shop.created", failed.consumer, {}, 1)
    with _redelivered(tasks.run_event_handler) as run:
        run(*args)
    failed.refresh_from_db()
    assert calls == []
    assert failed.status == FailedEvent.Status.FAILED

    services.replay_failed_event(failed)
    failed.refresh_from_db()
    assert calls == [1]
    assert failed.status == FailedEvent.Status.RESOLVED
    assert failed.lost_deliveries == 0


@pytest.mark.django_db
def test_redelivery_leaves_a_final_failure_untouched():
    calls = []

    @register_handler("shop.created")
    def handler(event_id, payload):
        calls.append(1)

    failed = _failed(consumer=services.consumer_name(handler), attempts=5, last_error="ValueError")
    with _redelivered(tasks.dispatch_event) as run:
        run(str(failed.event_id), "shop.created", {})

    failed.refresh_from_db()
    assert calls == []  # seul un rejeu explicite relance un échec définitif
    assert (failed.status, failed.attempts, failed.last_error) == ("failed", 5, "ValueError")


# --- B2 : panne d'infrastructure ----------------------------------------------------------------


@pytest.mark.django_db
def test_database_outage_reschedules_every_handler_instead_of_losing_the_event():
    @register_handler("shop.created")
    def first(event_id, payload):
        pass

    @register_handler("shop.created")
    def second(event_id, payload):
        pass

    event_id = str(uuid.uuid4())
    down = OperationalError("base indisponible")
    with (
        mock.patch("apps.core.tasks.consume_event", side_effect=down),
        mock.patch("apps.core.tasks.record_handler_failure", side_effect=down),
        mock.patch(SCHEDULE) as scheduled,
    ):
        tasks.dispatch_event(event_id, "shop.created", {"k": 1})

    assert scheduled.call_count == 2
    for call, handler in zip(scheduled.call_args_list, (first, second), strict=True):
        consumer = services.consumer_name(handler)
        # Même numéro d'essai (1) : une panne d'infrastructure ne consomme pas les essais.
        assert call.kwargs["args"] == [event_id, "shop.created", consumer, {"k": 1}, 1]
        assert call.kwargs["kwargs"] == {"outages": 1}
        assert call.kwargs["countdown"] == services.retry_delay(1)
        assert call.kwargs["queue"] == "events"


@pytest.mark.django_db
def test_failure_to_record_does_not_stop_the_following_handlers():
    done = []

    @register_handler("shop.created")
    def broken(event_id, payload):
        raise ValueError("x")

    @register_handler("shop.created")
    def healthy(event_id, payload):
        done.append(1)

    with (
        mock.patch("apps.core.tasks.record_handler_failure", side_effect=OperationalError("x")),
        mock.patch(SCHEDULE) as scheduled,
    ):
        tasks.dispatch_event(str(uuid.uuid4()), "shop.created", {})

    assert done == [1]
    assert scheduled.call_count == 1
    assert scheduled.call_args.kwargs["args"][2].endswith("broken")


@pytest.mark.django_db
@override_settings(EVENT_HANDLER_BACKOFF_BASE=10.0, EVENT_HANDLER_BACKOFF_MAX=25.0)
@pytest.mark.parametrize(("outages", "delay"), [(0, 10.0), (1, 20.0), (5000, 25.0)])
def test_outage_retries_are_unbounded_with_a_capped_delay(outages, delay):
    @register_handler("shop.created")
    def handler(event_id, payload):
        pass

    consumer = services.consumer_name(handler)
    with (
        mock.patch("apps.core.tasks.consume_event", side_effect=OperationalError("x")),
        mock.patch("apps.core.tasks.record_handler_failure", side_effect=OperationalError("x")),
        mock.patch(SCHEDULE) as scheduled,
    ):
        tasks.run_event_handler(str(uuid.uuid4()), "shop.created", consumer, {}, 2, outages=outages)
    assert scheduled.call_args.kwargs["args"][-1] == 2
    assert scheduled.call_args.kwargs["kwargs"] == {"outages": outages + 1}
    assert scheduled.call_args.kwargs["countdown"] == delay


@pytest.mark.django_db
def test_message_goes_back_to_the_broker_when_nothing_can_be_scheduled():
    @register_handler("shop.created")
    def handler(event_id, payload):
        pass

    consumer = services.consumer_name(handler)
    event_id = str(uuid.uuid4())
    with (
        mock.patch("apps.core.tasks.consume_event", side_effect=OperationalError("x")),
        mock.patch("apps.core.tasks.record_handler_failure", side_effect=OperationalError("x")),
        mock.patch(SCHEDULE, side_effect=ConnectionError("broker")),
    ):
        with pytest.raises(Reject) as dispatch:
            tasks.dispatch_event(event_id, "shop.created", {})
        with pytest.raises(Reject) as retry:
            tasks.run_event_handler(event_id, "shop.created", consumer, {}, 1)
    assert dispatch.value.requeue is True
    assert retry.value.requeue is True


@pytest.mark.django_db
def test_event_is_handled_once_the_outage_is_over():
    calls = []

    @register_handler("shop.created")
    def handler(event_id, payload):
        calls.append(1)

    event_id = str(uuid.uuid4())
    real = services.consume_event
    with (
        mock.patch("apps.core.tasks.consume_event", side_effect=_fail_once_then(real)),
        mock.patch("apps.core.tasks.record_handler_failure", side_effect=OperationalError("x")),
    ):
        tasks.dispatch_event.delay(event_id, "shop.created", {}).get()

    assert calls == [1]
    assert ProcessedEvent.objects.filter(event_id=event_id).count() == 1


def _fail_once_then(real):
    state = {"down": True}

    def consume(*args):
        if state["down"]:
            state["down"] = False
            raise OperationalError("base indisponible")
        return real(*args)

    return consume


def test_malformed_event_id_fails_at_once_instead_of_being_retried_forever():
    with mock.patch(SCHEDULE) as scheduled:
        with pytest.raises(ValueError):
            tasks.dispatch_event("pas-un-uuid", "shop.created", {})
        with pytest.raises(ValueError):
            tasks.run_event_handler("pas-un-uuid", "shop.created", "x.y", {})
    scheduled.assert_not_called()


@pytest.mark.django_db
def test_outage_log_contains_neither_payload_nor_message(caplog):
    @register_handler("shop.created")
    def handler(event_id, payload):
        pass

    with (
        mock.patch(
            "apps.core.tasks.consume_event", side_effect=OperationalError("hote-secret 621234567")
        ),
        mock.patch(
            "apps.core.tasks.record_handler_failure", side_effect=OperationalError("hote-secret")
        ),
        mock.patch(SCHEDULE),
        caplog.at_level("DEBUG"),
    ):
        tasks.dispatch_event(str(uuid.uuid4()), "shop.created", {"note": "contenu-prive"})
    assert "OperationalError" in caplog.text
    assert "hote-secret" not in caplog.text
    assert "contenu-prive" not in caplog.text


# --- M1 : droits de l'action d'admin -------------------------------------------------------------


def _staff(*codenames):
    from django.contrib.auth.models import Permission

    from apps.accounts.models import User

    user = User.objects.create_superuser("+224622000019", password="x-test-password-1")
    user.is_superuser = False
    user.save()
    user.user_permissions.set(Permission.objects.filter(codename__in=codenames))
    assert user.user_permissions.count() == len(codenames)
    return user


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("codenames", "expected_calls"),
    [(["view_failedevent"], 0), (["view_failedevent", "change_failedevent"], 1)],
)
def test_replay_action_requires_the_change_permission(client, codenames, expected_calls):
    failed = _failed()
    client.force_login(_staff(*codenames))
    url = reverse("admin:core_failedevent_changelist")
    assert client.get(url).status_code == 200
    with mock.patch(SCHEDULE) as scheduled:
        client.post(url, {"action": "replay", "_selected_action": [failed.pk]}, follow=True)
    assert scheduled.call_count == expected_calls
    failed.refresh_from_db()
    assert (failed.status == FailedEvent.Status.RETRYING) is bool(expected_calls)


# --- M2 : jamais bloqué en `retrying` -------------------------------------------------------------


@pytest.mark.django_db
def test_replay_that_cannot_be_scheduled_stays_failed():
    failed = _failed()
    with (
        mock.patch(SCHEDULE, side_effect=ConnectionError("broker")),
        pytest.raises(services.ReplaySchedulingError),
    ):
        services.replay_failed_event(failed)
    failed.refresh_from_db()
    assert failed.status == FailedEvent.Status.FAILED


@pytest.mark.django_db
def test_replay_command_continues_after_a_failure_and_reports_it():
    for _ in range(3):
        _failed()
    out = StringIO()
    with (
        mock.patch(SCHEDULE, side_effect=[ConnectionError("broker"), None, None]),
        pytest.raises(CommandError, match="1"),
    ):
        call_command("replay_failed_events", all=True, stdout=out)
    assert "2 événement(s) rejoué(s)" in out.getvalue()
    assert FailedEvent.objects.filter(status=FailedEvent.Status.FAILED).count() == 1


@pytest.mark.django_db
def test_admin_replay_reports_the_failures_without_a_server_error(client):
    from apps.accounts.models import User

    ids = [_failed().pk, _failed().pk]
    client.force_login(User.objects.create_superuser("+224622000029", password="x-test-password-1"))
    with mock.patch(SCHEDULE, side_effect=[ConnectionError("broker"), None]):
        response = client.post(
            reverse("admin:core_failedevent_changelist"),
            {"action": "replay", "_selected_action": ids},
            follow=True,
        )
    assert response.status_code == 200
    text = " ".join(str(m) for m in response.context["messages"])
    assert "1 événement(s) rejoué(s)" in text
    assert "1 rejeu(x) non planifié(s)" in text


@pytest.mark.django_db
@override_settings(EVENT_RETRYING_STALE_AFTER=3600)
def test_stale_retrying_events_become_replayable():
    stale, recent, resolved = (
        _failed(FailedEvent.Status.RETRYING),
        _failed(FailedEvent.Status.RETRYING),
        _failed(FailedEvent.Status.RESOLVED),
    )
    old = timezone.now() - timedelta(seconds=3601)
    FailedEvent.objects.filter(pk__in=[stale.pk, resolved.pk]).update(updated_at=old)

    assert tasks.release_stale_retries() == 1

    for row in (stale, recent, resolved):
        row.refresh_from_db()
    assert stale.status == FailedEvent.Status.FAILED
    assert recent.status == FailedEvent.Status.RETRYING
    assert resolved.status == FailedEvent.Status.RESOLVED


def test_stale_retries_are_released_periodically_after_the_longest_delay():
    names = {entry["task"] for entry in settings.CELERY_BEAT_SCHEDULE.values()}
    assert "apps.core.tasks.release_stale_retries" in names
    assert settings.EVENT_RETRYING_STALE_AFTER > settings.EVENT_HANDLER_BACKOFF_MAX


# --- M3 : rejeu concurrent ----------------------------------------------------------------------


@pytest.mark.django_db
def test_replay_with_a_stale_instance_is_refused():
    failed = _failed()
    same_row = models.FailedEvent.objects.get(pk=failed.pk)
    with mock.patch(SCHEDULE) as scheduled:
        services.replay_failed_event(failed)
        with pytest.raises(ValueError):
            services.replay_failed_event(same_row)
    assert scheduled.call_count == 1


@pytest.mark.django_db(transaction=True)
def test_concurrent_replays_schedule_a_single_series():
    from django.db import connection

    pk = _failed().pk
    barrier = threading.Barrier(4)
    outcomes = []

    def replay():
        try:
            row = FailedEvent.objects.get(pk=pk)
            barrier.wait(timeout=5)  # tous ont lu `failed` avant d'écrire
            services.replay_failed_event(row)
            outcomes.append("ok")
        except ValueError:
            outcomes.append("refusé")
        finally:
            connection.close()

    with mock.patch(SCHEDULE) as scheduled:
        threads = [threading.Thread(target=replay) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=15)
    assert sorted(outcomes) == ["ok", "refusé", "refusé", "refusé"]
    assert scheduled.call_count == 1
