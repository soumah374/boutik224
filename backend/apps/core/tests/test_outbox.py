import pytest
from django.db import transaction

from apps.core.models import OutboxEvent
from apps.core.outbox import OutboxError, enqueue


@pytest.mark.django_db
def test_enqueue_persists_pending_event_in_current_transaction():
    event = enqueue("shop.created", {"shop_id": 1})
    event.refresh_from_db()
    assert event.event_type == "shop.created"
    assert event.payload == {"shop_id": 1}
    assert event.processed_at is None
    assert event.attempts == 0


@pytest.mark.django_db(transaction=True)
def test_enqueue_is_rolled_back_with_the_business_transaction():
    with pytest.raises(RuntimeError), transaction.atomic():
        enqueue("shop.created", {"shop_id": 1})
        raise RuntimeError("échec métier")
    assert OutboxEvent.objects.count() == 0


@pytest.mark.django_db(transaction=True)
def test_enqueue_is_committed_with_the_business_transaction():
    with transaction.atomic():
        enqueue("shop.created", {"shop_id": 2})
    assert OutboxEvent.objects.filter(event_type="shop.created").count() == 1


@pytest.mark.django_db(transaction=True)
def test_enqueue_outside_transaction_is_refused():
    with pytest.raises(OutboxError):
        enqueue("shop.created", {})
    assert OutboxEvent.objects.count() == 0


@pytest.mark.django_db
def test_pending_selector_returns_oldest_unprocessed_first():
    from apps.core.selectors import pending_events

    first = enqueue("a", {})
    second = enqueue("b", {})
    done = enqueue("c", {})
    OutboxEvent.objects.filter(pk=done.pk).update(processed_at="2026-01-01T00:00:00Z")
    assert list(pending_events()) == [first, second]
