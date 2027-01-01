"""BE-015-a : suppression du compte pendant une écriture sur la vitrine (vraie base, threads)."""

import time

import pytest
from django.db import DatabaseError, transaction

from apps.accounts import services as account_services
from apps.accounts.models import User
from apps.accounts.tests.factories import ProUserFactory
from apps.core.exceptions import DomainError
from apps.listings.tests.factories import ReadyMediaFactory
from apps.shops import services
from apps.shops.models import Shop, ShopPhoto, ShopRealization

from .factories import ActiveShopFactory, ShopFactory
from .helpers import give_photo
from .test_realizations_concurrency import in_thread

pytestmark = pytest.mark.django_db(transaction=True)


def rename(shop, owner):
    services.update_shop(owner, shop, name="Revenu")


def publish(shop, owner):
    services.activate_shop(owner, shop)


def add_photo(shop, owner):
    give_photo(shop, owner)


def add_realization(shop, owner):
    services.add_realization(owner, shop, ReadyMediaFactory(owner=owner).pk)


def suspend(shop, owner):
    services.suspend_shop(shop.pk)


def outcome_of(work):
    results: list[str] = []

    def run():
        try:
            work()
            results.append("done")
        except DomainError as error:
            results.append(error.code)
        except Exception as error:  # noqa: BLE001 - remonté dans l'assertion
            results.append(type(error).__name__)

    return results, run


@pytest.mark.parametrize("operation", [rename, publish, add_photo, add_realization, suspend])
def test_a_write_started_during_the_deletion_waits_and_is_refused(operation):
    shop = ActiveShopFactory()
    if operation is publish:
        Shop.objects.filter(pk=shop.pk).update(status=Shop.Status.PHONE_VERIFIED)
    stale, owner = Shop.objects.get(pk=shop.pk), User.objects.get(pk=shop.owner_id)
    results, run = outcome_of(lambda: operation(stale, owner))

    with transaction.atomic():
        account_services.anonymize_account(User.objects.get(pk=owner.pk))
        thread = in_thread(run)
        thread.join(timeout=1)
        assert thread.is_alive(), "l'écriture n'a pas attendu la suppression du compte"
    thread.join(timeout=10)

    publishing = operation in (add_photo, add_realization)
    refusal = "account_deleted" if publishing else "invalid_transition"
    assert results == [refusal]
    closed = Shop.objects.get(pk=shop.pk)
    assert (closed.status, closed.name) == (Shop.Status.CLOSED, "")
    assert not ShopPhoto.objects.filter(shop=closed).exists()
    assert not ShopRealization.objects.filter(shop=closed).exists()


def test_a_write_in_progress_is_erased_by_the_deletion_that_waited_for_it():
    shop = ActiveShopFactory()
    owner = User.objects.get(pk=shop.owner_id)
    results, run = outcome_of(lambda: account_services.anonymize_account(owner))

    with transaction.atomic():
        give_photo(shop, User.objects.get(pk=owner.pk))
        thread = in_thread(run)
        thread.join(timeout=1)
        assert thread.is_alive(), "la suppression n'a pas attendu l'écriture en cours"
    thread.join(timeout=10)

    assert results == ["done"]
    assert Shop.objects.get(pk=shop.pk).status == Shop.Status.CLOSED
    assert not ShopPhoto.objects.filter(shop=shop).exists()


def test_a_shop_cannot_be_created_while_its_account_is_being_deleted():
    owner = ProUserFactory(verified=True)
    stale = User.objects.get(pk=owner.pk)
    results, run = outcome_of(lambda: services.create_shop(stale, name="Fantôme"))

    with transaction.atomic():
        account_services.anonymize_account(User.objects.get(pk=owner.pk))
        thread = in_thread(run)
        thread.join(timeout=1)
        assert thread.is_alive()
    thread.join(timeout=10)

    assert results == ["account_deleted"]
    assert not Shop.objects.filter(owner_id=owner.pk).exists()


def test_a_shop_write_never_holds_the_shop_while_waiting_for_its_owner():
    """Ordre des verrous (compte puis vitrine) : sinon interblocage avec la suppression."""
    shop = ShopFactory()
    stale, owner = Shop.objects.get(pk=shop.pk), User.objects.get(pk=shop.owner_id)
    results, run = outcome_of(lambda: services.update_shop(owner, stale, name="Nouveau"))

    with transaction.atomic():
        User.objects.select_for_update().get(pk=owner.pk)
        thread = in_thread(run)
        time.sleep(1)
        try:
            Shop.objects.select_for_update(nowait=True).get(pk=shop.pk)
        except DatabaseError:
            pytest.fail("la vitrine est verrouillée par une écriture qui attend le compte")
    thread.join(timeout=10)
    assert results == ["done"]
