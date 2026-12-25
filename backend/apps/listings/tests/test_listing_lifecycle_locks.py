"""Concurrence du cycle de vie (BE-025) : la tâche n'écrase ni n'attend une écriture en cours
(vraie base, threads)."""

from datetime import timedelta

import pytest
from django.db import connection, transaction
from django.utils import timezone

from apps.listings import lifecycle_services, listing_services
from apps.listings.models import Listing

from .lifecycle_helpers import lifecycle_events, published_at_time, status_of
from .listing_helpers import active_shop
from .test_listing_locks import start

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def shop(s3):
    return active_shop()


def stale(shop) -> int:
    """Publiée et sans mise à jour depuis plus de 60 jours, à l'heure réelle."""
    return published_at_time(shop, timezone.now() - timedelta(days=61))


def run_beside(write, shop_id_to_check: int):
    """Exécute la tâche pendant que `write` tient son verrou : elle doit finir sans attendre."""
    with transaction.atomic():
        write()
        thread, outcome = start(lifecycle_services.apply_lifecycle)
        thread.join(timeout=5)
        assert not thread.is_alive(), "la tâche a attendu le verrou d'une écriture"
    thread.join(timeout=10)
    assert outcome == ["done"]
    return status_of(shop_id_to_check)


@pytest.mark.parametrize(
    ("act", "expected"),
    [
        (lambda shop, i: listing_services.mark_sold(shop.owner, i), "sold"),
        (lambda shop, i: listing_services.suspend_listing(i), "suspended"),
        (lambda shop, i: listing_services.update_listing(shop.owner, i, price=2000), "published"),
    ],
    ids=["sale", "suspension", "update"],
)
def test_a_write_in_progress_is_neither_waited_for_nor_overwritten(shop, act, expected):
    busy, free = stale(shop), stale(shop)

    assert run_beside(lambda: act(shop, busy), busy) == expected

    assert status_of(free) == "expired"
    assert [e["listing_ids"] for e in lifecycle_events("listing.expired")] == [[free]]


def test_a_listing_updated_after_the_search_is_checked_again(shop, monkeypatch):
    """La liste des vitrines est lue avant les verrous : l'annonce mise à jour entre-temps est
    réexaminée, pas expirée d'après la première lecture."""
    listing_id = stale(shop)
    move = lifecycle_services._move_batch

    def update_first(*args):
        listing_services.update_listing(shop.owner, listing_id, price=2000)
        return move(*args)

    monkeypatch.setattr(lifecycle_services, "_move_batch", update_first)

    lifecycle_services.apply_lifecycle()

    assert status_of(listing_id) == "published"


def test_two_runs_at_once_notify_once(shop):
    """La seconde exécution saute les lignes que la première tient."""
    listing_id = stale(shop)
    with transaction.atomic():
        lifecycle_services.apply_lifecycle()
        thread, outcome = start(lifecycle_services.apply_lifecycle)
        thread.join(timeout=5)
        assert not thread.is_alive(), "la seconde exécution a attendu la première"
    thread.join(timeout=10)

    assert outcome == ["done"]
    assert len(lifecycle_events("listing.expired")) == 1
    assert Listing.objects.get(pk=listing_id).status == "expired"


def test_only_the_listing_rows_are_locked(shop):
    """Ni la vitrine ni le compte, joints pour filtrer : une suppression de compte ou une
    modification de vitrine n'attend pas la tâche, et l'ordre des verrous de BE-024 tient."""
    stale(shop)

    def check_others_are_free():
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("SELECT 1 FROM shops_shop FOR UPDATE NOWAIT")
            cursor.execute("SELECT 1 FROM accounts_user FOR UPDATE NOWAIT")

    with transaction.atomic():
        lifecycle_services.apply_lifecycle()
        thread, outcome = start(check_others_are_free)
        thread.join(timeout=5)
    thread.join(timeout=10)

    assert outcome == ["done"]
