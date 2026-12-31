"""Tarifs saisis et retirés sans rien modifier ni supprimer (BE-065)."""

from datetime import timedelta

import pytest
from django.db import transaction
from django.utils import timezone
from freezegun import freeze_time

from apps.payments import selectors, tariff_services
from apps.payments.errors import (
    InvalidTariffError,
    TariffConflictError,
    TariffNotFoundError,
    TariffNotWithdrawableError,
)
from apps.payments.models import PaymentOrder, Tariff, TariffWithdrawal
from apps.referentials.tests.factories import CommuneFactory
from apps.shops.tests.test_realizations_concurrency import in_thread

from .factories import TariffFactory
from .helpers import boost_request, post_order, published_listing

pytestmark = pytest.mark.django_db


def create(amount=1_000, **fields):
    data = {"product": "listing_boost", "duration_days": 7, "commune_id": None, **fields}
    return tariff_services.create_tariff(amount=amount, **data)


def price(commune_id=None, at=None, duration=7):
    found = selectors.tariff_in_force(
        "listing_boost", duration_days=duration, commune_id=commune_id, at=at or timezone.now()
    )
    return None if found is None else found.amount


def later(**delta):
    return timezone.now() + timedelta(**delta)


def test_an_immediate_tariff_replaces_the_price_and_keeps_the_history():
    first = create(1_000)

    second = create(2_000)

    assert (first.created, first.previous_amount) == (True, None)
    assert (second.created, second.previous_amount) == (True, 1_000)
    assert price() == 2_000
    assert price(at=first.tariff.effective_from) == 1_000
    assert Tariff.objects.count() == 2


def test_a_new_tariff_applies_to_new_orders_only(api_client):
    create(1_000)
    listing = published_listing()
    api_client.force_authenticate(listing.shop.owner)
    zone = CommuneFactory()
    old = post_order(api_client, boost_request(listing, zone)).json()

    create(2_500)
    new = post_order(api_client, boost_request(listing, zone)).json()

    assert (old["amount"], new["amount"]) == (1_000, 2_500)
    assert PaymentOrder.objects.get(pk=old["id"]).amount == 1_000


def test_a_future_tariff_waits_for_its_date():
    create(1_000)
    start = later(days=2)

    create(3_000, effective_from=start)

    assert price() == 1_000
    with freeze_time(start):
        assert price() == 3_000


def test_the_first_tariff_of_a_commune_replaces_the_general_price():
    zone = CommuneFactory()
    create(1_000)

    written = create(4_000, commune_id=zone.pk)

    assert written.previous_amount == 1_000


def test_the_previous_price_is_the_one_applicable_at_the_date_of_effect():
    zone = CommuneFactory()
    create(1_000)
    create(1_500, effective_from=later(days=1))

    written = create(4_000, commune_id=zone.pk, effective_from=later(days=2))

    assert written.previous_amount == 1_500


def test_a_tariff_cannot_start_in_the_past():
    with pytest.raises(InvalidTariffError):
        create(effective_from=later(seconds=-1))

    assert not Tariff.objects.exists()


@pytest.mark.parametrize("delay", [None, timedelta(days=2)])
def test_replaying_a_creation_adds_nothing(delay):
    start = None if delay is None else timezone.now() + delay
    first = create(1_000, effective_from=start)

    again = create(1_000, effective_from=start)

    assert (again.created, again.tariff.pk) == (False, first.tariff.pk)
    assert Tariff.objects.count() == 1


def test_replaying_a_future_tariff_after_its_date_adds_nothing():
    start = later(days=2)
    first = create(1_000, effective_from=start)

    with freeze_time(start + timedelta(minutes=1)):
        assert create(1_000, effective_from=start).tariff.pk == first.tariff.pk


def test_two_different_tariffs_cannot_start_at_the_same_instant():
    start = later(days=2)
    create(1_000, effective_from=start)

    with pytest.raises(TariffConflictError):
        create(2_000, effective_from=start)


def test_withdrawing_the_tariff_in_force_stops_the_offer_and_brings_nothing_back():
    create(1_000)
    current = create(2_000).tariff
    before = timezone.now()

    tariff_services.withdraw_tariff(current.pk)

    assert price() is None
    assert price(at=before) == 2_000
    assert Tariff.objects.count() == 2


def test_without_its_own_tariff_a_commune_returns_to_the_general_one():
    zone = CommuneFactory()
    create(1_000)
    own = create(4_000, commune_id=zone.pk).tariff

    tariff_services.withdraw_tariff(own.pk)

    assert price(zone.pk) == 1_000


def test_withdrawing_a_future_tariff_cancels_it_only():
    create(1_000)
    future = create(3_000, effective_from=later(days=2)).tariff

    tariff_services.withdraw_tariff(future.pk)

    with freeze_time(later(days=3)):
        assert price() == 1_000


def test_a_new_tariff_reopens_a_withdrawn_offer():
    tariff_services.withdraw_tariff(create(1_000).tariff.pk)

    result = create(1_000)

    assert (result.created, result.previous_amount, price()) == (True, None, 1_000)


def test_replaying_a_withdrawal_adds_nothing():
    tariff = create().tariff

    first = tariff_services.withdraw_tariff(tariff.pk)
    again = tariff_services.withdraw_tariff(tariff.pk)

    assert (first.created, again.created) == (True, False)
    assert TariffWithdrawal.objects.count() == 1


def test_a_replaced_tariff_cannot_be_withdrawn():
    old = create(1_000).tariff
    create(2_000)

    with pytest.raises(TariffNotWithdrawableError):
        tariff_services.withdraw_tariff(old.pk)


def test_an_unknown_tariff_cannot_be_withdrawn():
    with pytest.raises(TariffNotFoundError):
        tariff_services.withdraw_tariff(999_999)


def test_lines_are_neither_changed_nor_deleted():
    tariff = create().tariff
    withdrawal = tariff_services.withdraw_tariff(tariff.pk).tariff.withdrawal

    for row in (tariff, withdrawal):
        with pytest.raises(TypeError):
            row.save()
        with pytest.raises(TypeError):
            row.delete()


def test_each_line_has_its_state():
    past = TariffFactory(effective_from=later(days=-9))
    current = create(2_000).tariff
    future = create(3_000, effective_from=later(days=2)).tariff
    removed = create(3_000, duration_days=30).tariff
    tariff_services.withdraw_tariff(removed.pk)

    states = {row.pk: row.state for row in selectors.tariffs_with_state()}

    assert states == {
        past.pk: "past",
        current.pk: "in_force",
        future.pk: "upcoming",
        removed.pk: "withdrawn",
    }


@pytest.mark.django_db(transaction=True)
def test_two_simultaneous_creations_write_one_line():
    outcome: list[bool] = []

    with transaction.atomic():
        create(1_000)
        thread = in_thread(lambda: outcome.append(create(1_000).created))
        thread.join(timeout=1)
        assert thread.is_alive(), "la seconde saisie n'a pas attendu la première"
    thread.join(timeout=10)

    assert outcome == [False]
    assert Tariff.objects.count() == 1
