import pytest
from django.db import transaction

from apps.core.models import OutboxEvent
from apps.core.outbox import OutboxError, publish_event


@pytest.mark.django_db
def test_publish_event_persists_pending_event_in_current_transaction():
    event = publish_event("shop.created", {"shop_id": 1})
    event.refresh_from_db()
    assert event.event_type == "shop.created"
    assert event.payload == {"shop_id": 1}
    assert event.published_at is None
    assert event.attempts == 0
    assert event.last_error == ""


@pytest.mark.django_db(transaction=True)
def test_publish_event_is_rolled_back_with_the_business_transaction():
    with pytest.raises(RuntimeError), transaction.atomic():
        publish_event("shop.created", {"shop_id": 1})
        raise RuntimeError("échec métier")
    assert OutboxEvent.objects.count() == 0


@pytest.mark.django_db(transaction=True)
def test_publish_event_is_committed_with_the_business_transaction():
    with transaction.atomic():
        publish_event("shop.created", {"shop_id": 2})
    assert OutboxEvent.objects.filter(event_type="shop.created").count() == 1


@pytest.mark.django_db(transaction=True)
def test_publish_event_outside_transaction_is_refused():
    with pytest.raises(OutboxError):
        publish_event("shop.created", {})
    assert OutboxEvent.objects.count() == 0


@pytest.mark.django_db
def test_pending_selector_returns_oldest_unprocessed_first():
    from apps.core.selectors import pending_events

    first = publish_event("a", {})
    second = publish_event("b", {})
    done = publish_event("c", {})
    OutboxEvent.objects.filter(pk=done.pk).update(published_at="2026-01-01T00:00:00Z")
    assert list(pending_events()) == [first, second]
