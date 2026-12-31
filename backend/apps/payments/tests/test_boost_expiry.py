"""Fin automatique du boost (BE-048)."""

import pytest
from django.conf import settings
from freezegun import freeze_time

from apps.listings import boost_services
from apps.referentials.tests.factories import CommuneFactory

from .boost_helpers import (
    T0,
    boosted,
    confirm,
    day,
    deliver_paid,
    order_for,
    reload,
    reload_order,
    sweep,
)

pytestmark = pytest.mark.django_db


def test_a_boost_ends_by_itself_at_its_end_date():
    with freeze_time(T0):
        listing, order = boosted()

    with freeze_time(day(7, seconds=-1)):
        sweep()
        assert reload(listing).status == "boosted"
        assert reload_order(order).status == "service_activated"
    with freeze_time(day(7)):
        sweep()
        sweep()  # rejouable

    assert reload(listing).status == "published"
    assert reload_order(order).status == "completed"


def test_the_sweep_goes_through_every_batch(settings):
    settings.LISTING_LIFECYCLE_BATCH_SIZE = 1
    with freeze_time(T0):
        items = [boosted() for _ in range(3)]

    with freeze_time(day(7)):
        sweep()

    assert [reload(listing).status for listing, _ in items] == ["published"] * 3
    assert [reload_order(order).status for _, order in items] == ["completed"] * 3


@pytest.mark.parametrize(
    "task", ["apps.listings.tasks.sync_listing_boosts", "apps.payments.tasks.process_boosts"]
)
def test_beat_runs_the_boost_tasks_every_minute(task):
    entries = [e for e in settings.CELERY_BEAT_SCHEDULE.values() if e["task"] == task]

    assert [entry["schedule"] for entry in entries] == [60.0]


def test_a_finished_boost_is_not_shown_as_sponsored_before_the_sweep(api_client):
    """Les applications lisent « sponsorisé » dans `status` : la réponse ne dépend pas de beat."""
    with freeze_time(T0):
        listing, _ = boosted()

    with freeze_time(day(7)):
        response = api_client.get(f"/api/v1/listings/{listing.pk}/")

    assert response.json()["status"] == "published"


def test_a_listing_that_fails_does_not_stop_the_sweep(monkeypatch):
    with freeze_time(T0):
        items = [boosted() for _ in range(2)]
    end = boost_services._end

    def fail_on_first(listing):
        if listing.pk == items[0][0].pk:
            raise RuntimeError("panne")
        end(listing)

    monkeypatch.setattr(boost_services, "_end", fail_on_first)

    with freeze_time(day(7)):
        sweep()

    assert [reload(listing).status for listing, _ in items] == ["boosted", "published"]


def test_an_order_is_completed_when_the_running_boost_is_of_another_commune():
    """La commande suivante démarre avant que la tâche des commandes ait clos la précédente."""
    with freeze_time(T0):
        listing, first = boosted()
    with freeze_time(day(7)):
        second = order_for(listing, CommuneFactory())
        confirm(second)
        deliver_paid(second)
        sweep()

    assert reload_order(first).status == "completed"
    assert reload_order(second).status == "service_activated"
