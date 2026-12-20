import uuid

import pytest
from django.db import IntegrityError

from apps.core.events import clear_handlers, handlers_for, register_handler
from apps.core.models import ProcessedEvent
from apps.core.services import consume_event


@pytest.fixture(autouse=True)
def _clean_registry():
    clear_handlers()
    yield
    clear_handlers()


@pytest.mark.django_db
def test_event_received_twice_is_handled_once():
    calls = []
    event_id = str(uuid.uuid4())
    handler = lambda eid, payload: calls.append(payload)  # noqa: E731

    assert consume_event(event_id, "c1", handler, {"n": 1}) is True
    assert consume_event(event_id, "c1", handler, {"n": 1}) is False
    assert calls == [{"n": 1}]
    assert ProcessedEvent.objects.filter(event_id=event_id).count() == 1


@pytest.mark.django_db
def test_distinct_consumers_each_handle_the_same_event_once():
    calls = []
    event_id = str(uuid.uuid4())
    consume_event(event_id, "c1", lambda e, p: calls.append("c1"), {})
    consume_event(event_id, "c2", lambda e, p: calls.append("c2"), {})
    consume_event(event_id, "c2", lambda e, p: calls.append("c2"), {})
    assert calls == ["c1", "c2"]


@pytest.mark.django_db(transaction=True)
def test_failing_handler_is_not_marked_processed_and_can_be_retried():
    event_id = str(uuid.uuid4())
    state = {"fail": True}

    def handler(eid, payload):
        if state["fail"]:
            raise ValueError("boom")

    with pytest.raises(ValueError):
        consume_event(event_id, "c1", handler, {})
    assert ProcessedEvent.objects.count() == 0

    state["fail"] = False
    assert consume_event(event_id, "c1", handler, {}) is True
    assert ProcessedEvent.objects.count() == 1


@pytest.mark.django_db(transaction=True)
def test_handler_side_effects_roll_back_with_failure():
    from apps.core.models import OutboxEvent

    event_id = str(uuid.uuid4())

    def handler(eid, payload):
        OutboxEvent.objects.create(event_type="side", payload={})
        raise ValueError("boom")

    with pytest.raises(ValueError):
        consume_event(event_id, "c1", handler, {})
    assert OutboxEvent.objects.count() == 0


@pytest.mark.django_db(transaction=True)
def test_unique_constraint_on_event_and_consumer():
    event_id = uuid.uuid4()
    ProcessedEvent.objects.create(event_id=event_id, consumer="c1")
    with pytest.raises(IntegrityError):
        ProcessedEvent.objects.create(event_id=event_id, consumer="c1")


@pytest.mark.django_db
def test_dispatch_task_runs_registered_handlers_once_even_if_delivered_twice():
    from apps.core.tasks import dispatch_event

    calls = []

    @register_handler("shop.created")
    def on_shop_created(event_id, payload):
        calls.append(payload)

    assert handlers_for("shop.created") == [on_shop_created]
    event_id = str(uuid.uuid4())
    dispatch_event.delay(event_id, "shop.created", {"shop_id": 1}).get()
    dispatch_event.delay(event_id, "shop.created", {"shop_id": 1}).get()
    assert calls == [{"shop_id": 1}]


@pytest.mark.django_db
def test_dispatch_ignores_event_types_without_handler():
    from apps.core.tasks import dispatch_event

    dispatch_event.delay(str(uuid.uuid4()), "unknown", {}).get()
    assert ProcessedEvent.objects.count() == 0


@pytest.mark.django_db
def test_invalid_event_id_is_rejected():
    with pytest.raises(ValueError):
        consume_event("pas-un-uuid", "c1", lambda e, p: None, {})
