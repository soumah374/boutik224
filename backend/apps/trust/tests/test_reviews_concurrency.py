"""BE-034 : avis simultanés sur une même vitrine, ou sur une même prestation."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier

import pytest
from django.db import connection

from apps.shops.models import Shop
from apps.trust import services
from apps.trust.errors import ReviewExistsError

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
        lambda visit=visit, rating=rating: services.create_review(visit.client, visit.pk, rating)
        for visit, rating in zip(visits, [1, 2, 3, 4, 5, 5], strict=True)
    ]

    assert run_together(jobs) == ["ok"] * 6

    shop = Shop.objects.get(pk=shop.pk)
    assert (shop.rating_average, shop.rating_count) == (Decimal("3.33"), 6)


def test_a_double_tap_writes_one_review():
    visit = ConfirmedTransactionFactory()
    job = lambda: services.create_review(visit.client, visit.pk, 4)  # noqa: E731

    assert run_together([job] * 4) == ["exists"] * 3 + ["ok"]
