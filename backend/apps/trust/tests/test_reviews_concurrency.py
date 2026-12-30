"""BE-034 : avis simultanés sur une même vitrine, ou sur une même prestation."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier, Thread

import pytest
from django.db import connection, transaction

from apps.shops.models import Shop
from apps.trust import review_services
from apps.trust.errors import NoConfirmedTransactionError, ReviewExistsError
from apps.trust.models import Transaction

from .factories import ConfirmedTransactionFactory
from .helpers import make_shop

pytestmark = pytest.mark.django_db(transaction=True)


def run_together(jobs):
    barrier = Barrier(len(jobs))

    def run(job):
        try:
            barrier.wait(timeout=10)
            job()
            return "ok"
        except ReviewExistsError:
            return "exists"
        finally:
            connection.close()

    with ThreadPoolExecutor(len(jobs)) as pool:
        return sorted(pool.map(run, jobs))


def test_simultaneous_reviews_all_count_in_the_average():
    shop = make_shop()
    visits = [ConfirmedTransactionFactory(shop=shop) for _ in range(6)]
    jobs = [
        lambda visit=visit, rating=rating: review_services.create_review(
            visit.client, visit.pk, rating
        )
        for visit, rating in zip(visits, [1, 2, 3, 4, 5, 5], strict=True)
    ]

    assert run_together(jobs) == ["ok"] * 6

    shop = Shop.objects.get(pk=shop.pk)
    assert (shop.rating_average, shop.rating_count) == (Decimal("3.33"), 6)


def test_a_double_tap_writes_one_review():
    visit = ConfirmedTransactionFactory()

    def job():
        review_services.create_review(visit.client, visit.pk, 4)

    assert run_together([job] * 4) == ["exists"] * 3 + ["ok"]


def test_a_review_waits_for_a_cancellation_in_progress():
    """Sans le verrou de la prestation, l'avis d'une visite annulée serait publié et compté."""
    visit = ConfirmedTransactionFactory()
    outcome = []

    def write():
        try:
            review_services.create_review(visit.client, visit.pk, 1)
            outcome.append("written")
        except NoConfirmedTransactionError as error:
            outcome.append(error.code)
        finally:
            connection.close()

    thread = Thread(target=write)
    with transaction.atomic():
        locked = Transaction.objects.select_for_update().get(pk=visit.pk)
        locked.transition_to(Transaction.Status.CANCELLED)
        thread.start()
        thread.join(timeout=1)
        assert thread.is_alive(), "l'avis n'a pas attendu l'annulation"
    thread.join(timeout=10)

    assert outcome == ["no_confirmed_transaction"]
    assert Shop.objects.get(pk=visit.shop_id).rating_count == 0
