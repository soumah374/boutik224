"""Notification du propriétaire (BE-025) : événements d'outbox, regroupés par vitrine."""

import pytest
from django.db import transaction
from freezegun import freeze_time

from apps.listings import lifecycle_services

from .lifecycle_helpers import day, lifecycle_events, published_at_time, status_of
from .listing_helpers import active_shop

pytestmark = pytest.mark.django_db


@pytest.fixture
def shop(s3):
    return active_shop()


def run_at(when):
    with freeze_time(when):
        return lifecycle_services.apply_lifecycle()


def event(shop, *listing_ids):
    return {"version": 1, "shop_id": shop.pk, "listing_ids": list(listing_ids)}


def test_one_event_per_shop_names_every_expired_listing(shop):
    other = active_shop()
    first, second = published_at_time(shop), published_at_time(shop)
    third = published_at_time(other)

    run_at(day(60))

    assert lifecycle_events("listing.expired") == [
        event(shop, first, second),
        event(other, third),
    ]


def test_the_archive_is_notified_too(shop):
    listing_id = published_at_time(shop)
    run_at(day(60))

    run_at(day(150))

    assert lifecycle_events("listing.archived") == [event(shop, listing_id)]


def test_a_second_run_changes_and_notifies_nothing(shop):
    published_at_time(shop)
    run_at(day(60))

    report = run_at(day(61))

    assert len(lifecycle_events("listing.expired")) == 1
    assert lifecycle_events("listing.archived") == []
    assert (report.expired, report.archived) == (0, 0)


def test_the_listings_are_handled_in_batches(shop, settings):
    settings.LISTING_LIFECYCLE_BATCH_SIZE = 2
    ids = [published_at_time(shop) for _ in range(5)]

    report = run_at(day(60))

    assert [e["listing_ids"] for e in lifecycle_events("listing.expired")] == [
        ids[:2],
        ids[2:4],
        ids[4:],
    ]
    assert (report.expired, report.failed, report.interrupted) == (5, 0, False)


@pytest.mark.django_db(transaction=True)
def test_the_state_and_its_event_are_written_together(shop, monkeypatch):
    """Sans événement, pas de changement d'état : sinon le propriétaire ne serait jamais prévenu."""
    listing_id = published_at_time(shop)

    def broken(event_type, payload):
        assert transaction.get_connection().in_atomic_block
        raise RuntimeError

    monkeypatch.setattr(lifecycle_services, "publish_event", broken)

    run_at(day(60))

    assert status_of(listing_id) == "published"
