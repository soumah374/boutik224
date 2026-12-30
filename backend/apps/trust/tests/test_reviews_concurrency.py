"""BE-034 : avis simultanés sur une même vitrine, ou sur une même prestation."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier, Thread

import pytest
from django.db import connection, transaction

from apps.accounts.models import User
from apps.accounts.services import anonymize_account
from apps.core.exceptions import DomainError
from apps.shops.models import Shop
from apps.trust import review_services
from apps.trust.errors import NoConfirmedTransactionError, ReviewExistsError
from apps.trust.models import Review, Transaction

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


def _start(action) -> tuple[Thread, list]:
    outcome: list = []

    def run():
        try:
            action()
            outcome.append("ok")
        except DomainError as error:
            outcome.append(error.code)
        finally:
            connection.close()

    thread = Thread(target=run)
    thread.start()
    thread.join(timeout=1)
    return thread, outcome


def test_a_review_waits_for_the_deletion_of_its_author():
    visit = ConfirmedTransactionFactory()
    with transaction.atomic():
        anonymize_account(User.objects.get(pk=visit.client_id))
        thread, outcome = _start(
            lambda: review_services.create_review(visit.client, visit.pk, 5, "Nom de Kadiatou")
        )
        assert thread.is_alive(), "l'avis n'a pas attendu la suppression du compte"
    thread.join(timeout=10)

    assert outcome == ["account_unavailable"]
    assert not Review.objects.exists()


def test_a_withdrawal_waits_for_another_review_of_the_shop():
    """Sans verrou de la vitrine, chacun calcule la note sans voir l'écriture de l'autre."""
    shop = make_shop()
    first, second = (ConfirmedTransactionFactory(shop=shop) for _ in range(2))
    review_services.create_review(first.client, first.pk, 1)

    def withdraw():
        with transaction.atomic():
            review_services.withdraw_review(Transaction.objects.get(pk=first.pk))

    with transaction.atomic():
        review_services.create_review(second.client, second.pk, 5)
        thread, outcome = _start(withdraw)
        assert thread.is_alive(), "le retrait n'a pas attendu l'avis en cours"
    thread.join(timeout=10)

    assert outcome == ["ok"]
    shop = Shop.objects.get(pk=shop.pk)
    assert (shop.rating_average, shop.rating_count) == (Decimal("5.00"), 1)


def test_a_reply_in_progress_is_erased_with_the_account_of_the_client():
    visit = ConfirmedTransactionFactory()
    review = review_services.create_review(visit.client, visit.pk, 5)  # sans texte
    with transaction.atomic():
        review_services.reply_to_review(visit.shop.owner, visit.shop_id, review.pk, "Merci Awa")
        thread, outcome = _start(lambda: anonymize_account(User.objects.get(pk=visit.client_id)))
        assert thread.is_alive(), "la suppression n'a pas attendu la réponse en cours"
    thread.join(timeout=10)

    assert outcome == ["ok"]
    assert Review.objects.get(pk=review.pk).reply == ""
