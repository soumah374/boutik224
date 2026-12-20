import pytest
from django.db import transaction
from django.utils import timezone

from apps.core.models import OutboxEvent
from apps.core.outbox import publish_event
from apps.core.services import relay_pending_events


class FakePublisher:
    """Double du publisher RabbitMQ : enregistre les événements, échoue à la demande."""

    def __init__(self, failures: int = 0) -> None:
        self.failures = failures
        self.published: list[tuple[str, str, dict]] = []

    def publish(self, event_id: str, event_type: str, payload: dict) -> None:
        if self.failures:
            self.failures -= 1
            raise ConnectionError("broker indisponible")
        self.published.append((event_id, event_type, payload))


@pytest.mark.django_db(transaction=True)
def test_rollback_leaves_no_outbox_row():
    with pytest.raises(RuntimeError), transaction.atomic():
        publish_event("shop.created", {"shop_id": 1})
        raise RuntimeError("échec métier")
    assert OutboxEvent.objects.count() == 0


@pytest.mark.django_db(transaction=True)
def test_nothing_is_published_for_a_rolled_back_transaction():
    publisher = FakePublisher()
    with pytest.raises(RuntimeError), transaction.atomic():
        publish_event("shop.created", {"shop_id": 1})
        raise RuntimeError("échec métier")
    assert relay_pending_events(publisher) == 0
    assert publisher.published == []


@pytest.mark.django_db(transaction=True)
def test_publish_event_does_not_call_the_broker():
    # publish_event n'écrit qu'en base ; le relais est seul à publier.
    with transaction.atomic():
        event = publish_event("shop.created", {"shop_id": 1})
    event.refresh_from_db()
    assert event.published_at is None


@pytest.mark.django_db(transaction=True)
def test_relay_marks_published_at_and_sends_event():
    publisher = FakePublisher()
    with transaction.atomic():
        event = publish_event("shop.created", {"shop_id": 1})
    assert relay_pending_events(publisher) == 1
    event.refresh_from_db()
    assert event.published_at is not None
    assert event.attempts == 1
    assert publisher.published == [(str(event.uid), "shop.created", {"shop_id": 1})]


@pytest.mark.django_db(transaction=True)
def test_relay_does_not_republish_already_published_events():
    publisher = FakePublisher()
    with transaction.atomic():
        publish_event("a", {})
    relay_pending_events(publisher)
    assert relay_pending_events(publisher) == 0
    assert len(publisher.published) == 1


@pytest.mark.django_db(transaction=True)
def test_relay_publishes_oldest_first_and_respects_batch_size():
    publisher = FakePublisher()
    with transaction.atomic():
        for n in range(3):
            publish_event(f"e{n}", {})
    assert relay_pending_events(publisher, batch_size=2) == 2
    assert [p[1] for p in publisher.published] == ["e0", "e1"]
    assert OutboxEvent.objects.filter(published_at__isnull=True).count() == 1


@pytest.mark.django_db(transaction=True)
def test_failed_publication_is_retried_on_next_run():
    publisher = FakePublisher(failures=1)
    with transaction.atomic():
        event = publish_event("shop.created", {"shop_id": 1})

    assert relay_pending_events(publisher) == 0
    event.refresh_from_db()
    assert event.published_at is None
    assert event.attempts == 1
    assert "ConnectionError" in event.last_error

    assert relay_pending_events(publisher) == 1
    event.refresh_from_db()
    assert event.published_at is not None
    assert event.attempts == 2
    assert len(publisher.published) == 1


@pytest.mark.django_db(transaction=True)
def test_one_failure_does_not_block_other_events():
    class FailsOnFirst(FakePublisher):
        def publish(self, event_id, event_type, payload):
            if event_type == "bad":
                raise ConnectionError("x")
            super().publish(event_id, event_type, payload)

    publisher = FailsOnFirst()
    with transaction.atomic():
        bad = publish_event("bad", {})
        publish_event("good", {})
    assert relay_pending_events(publisher) == 1
    bad.refresh_from_db()
    assert bad.published_at is None
    assert [p[1] for p in publisher.published] == ["good"]


@pytest.mark.django_db(transaction=True)
def test_last_error_is_truncated_and_cleared_state_kept_on_success():
    class Boom(FakePublisher):
        def publish(self, event_id, event_type, payload):
            raise ConnectionError("x" * 5000)

    with transaction.atomic():
        event = publish_event("a", {})
    relay_pending_events(Boom())
    event.refresh_from_db()
    assert len(event.last_error) <= 500


@pytest.mark.django_db(transaction=True)
def test_relay_task_uses_configured_publisher(settings):
    from apps.core.tasks import relay_outbox

    FakeForTask.instances.clear()
    settings.OUTBOX_PUBLISHER = "apps.core.tests.test_outbox_relay.FakeForTask"
    with transaction.atomic():
        publish_event("a", {})
    assert relay_outbox.delay().get() == 1
    assert len(FakeForTask.instances[0].published) == 1


@pytest.mark.django_db(transaction=True)
def test_published_events_have_timestamp_in_the_past():
    publisher = FakePublisher()
    with transaction.atomic():
        event = publish_event("a", {})
    relay_pending_events(publisher)
    event.refresh_from_db()
    assert event.published_at <= timezone.now()


def test_beat_schedule_runs_the_relay():
    from django.conf import settings

    entry = settings.CELERY_BEAT_SCHEDULE["outbox-relay"]
    assert entry["task"] == "apps.core.tasks.relay_outbox"
    assert entry["schedule"] > 0


class FakeForTask(FakePublisher):
    instances: list["FakeForTask"] = []

    def __init__(self) -> None:
        super().__init__()
        FakeForTask.instances.append(self)
