"""Robustesse de la tâche planifiée (BE-025) : échecs isolés, durée bornée, reprise."""

import itertools

import pytest
from django.conf import settings
from freezegun import freeze_time

from apps.listings import lifecycle_services, tasks
from apps.listings.models import Listing

from .lifecycle_helpers import day, lifecycle_events, published_at_time, status_of
from .listing_helpers import active_shop

pytestmark = pytest.mark.django_db


@pytest.fixture
def shop(s3):
    return active_shop()


def run_at(when):
    with freeze_time(when):
        return lifecycle_services.apply_lifecycle()


@pytest.mark.parametrize("batch_size", [1, 50])
def test_one_listing_failure_does_not_stop_the_others(
    shop, settings, monkeypatch, caplog, batch_size
):
    settings.LISTING_LIFECYCLE_BATCH_SIZE = batch_size
    broken, fine = published_at_time(shop), published_at_time(shop)
    move = Listing.transition_to

    def flaky(listing, target, actor):
        move(listing, target, actor)
        if listing.pk == broken:
            raise RuntimeError("détail privé")

    monkeypatch.setattr(Listing, "transition_to", flaky)

    report = run_at(day(60))

    assert (status_of(broken), status_of(fine)) == ("published", "expired")
    assert [e["listing_ids"] for e in lifecycle_events("listing.expired")] == [[fine]]
    assert (report.expired, report.failed) == (1, 1)
    assert f"listing={broken} error=RuntimeError" in caplog.text
    assert "détail privé" not in caplog.text


def test_one_shop_failure_does_not_stop_the_others(shop, monkeypatch, caplog):
    other = active_shop()
    stuck, fine = published_at_time(shop), published_at_time(other)
    publish = lifecycle_services.publish_event

    def flaky(event_type, payload):
        if payload["shop_id"] == shop.pk:
            raise RuntimeError("détail privé")
        publish(event_type, payload)

    monkeypatch.setattr(lifecycle_services, "publish_event", flaky)

    report = run_at(day(60))

    assert (status_of(stuck), status_of(fine)) == ("published", "expired")
    assert report.failed == 1
    assert f"shop={shop.pk} error=RuntimeError" in caplog.text
    assert "détail privé" not in caplog.text


def seconds_per_call(monkeypatch, step: int) -> None:
    """À appeler DANS `freeze_time`, qui remplace sinon ce faux chronomètre par le sien."""
    ticks = itertools.count(0, step)
    monkeypatch.setattr(lifecycle_services, "monotonic", lambda: next(ticks))


def test_the_run_stops_at_its_time_budget_and_resumes(shop, settings, monkeypatch):
    settings.LISTING_LIFECYCLE_BATCH_SIZE = 1
    settings.LISTING_LIFECYCLE_MAX_SECONDS = 10
    ids = [published_at_time(shop) for _ in range(3)]
    with freeze_time(day(60)):
        seconds_per_call(monkeypatch, 6)
        report = lifecycle_services.apply_lifecycle()

    assert report.interrupted
    assert 0 < report.expired < 3
    monkeypatch.undo()
    assert run_at(day(60)).expired == 3 - report.expired
    assert {status_of(i) for i in ids} == {"expired"}


@pytest.mark.parametrize(("step", "again"), [(6, True), (0, False)])
def test_an_interrupted_task_schedules_its_continuation(
    shop, settings, monkeypatch, step, again
):
    settings.LISTING_LIFECYCLE_BATCH_SIZE = 1
    settings.LISTING_LIFECYCLE_MAX_SECONDS = 10
    for _ in range(3):
        published_at_time(shop)
    scheduled = []
    monkeypatch.setattr(
        tasks.apply_listing_lifecycle, "apply_async", lambda **kw: scheduled.append(kw)
    )

    with freeze_time(day(60)):
        seconds_per_call(monkeypatch, step)
        tasks.apply_listing_lifecycle()

    assert scheduled == ([{"countdown": 60}] if again else [])


def test_the_task_runs_once_a_day_in_the_conakry_morning():
    entry = settings.CELERY_BEAT_SCHEDULE["listings-lifecycle"]

    assert entry["task"] == tasks.apply_listing_lifecycle.name
    assert (entry["schedule"].hour, entry["schedule"].minute) == ({8}, {0})
