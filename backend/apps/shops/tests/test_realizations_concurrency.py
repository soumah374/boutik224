"""La limite de 30 tient sous concurrence : écritures sérialisées par le verrou de la vitrine."""

import threading

import pytest
from django.db import connection, transaction
from django.db.models import F

from apps.listings.tests.factories import ReadyMediaFactory
from apps.shops import services
from apps.shops.errors import InvalidOrderError, RealizationLimitError
from apps.shops.models import Shop, ShopRealization

from .factories import ShopFactory, ShopRealizationFactory

pytestmark = pytest.mark.django_db(transaction=True)


def almost_full_shop(count: int = 29):
    shop = ShopFactory()
    for position in range(count):
        ShopRealizationFactory(shop=shop, position=position)
    return shop


def in_thread(work):
    def run():
        try:
            work()
        finally:
            connection.close()

    thread = threading.Thread(target=run)
    thread.start()
    return thread


def test_an_addition_waits_for_the_writer_holding_the_shop():
    shop = almost_full_shop()
    media = ReadyMediaFactory(owner=shop.owner)
    outcome: list[str] = []

    def add():
        try:
            services.add_realization(shop.owner, shop, media.pk)
            outcome.append("added")
        except RealizationLimitError:
            outcome.append("full")

    with transaction.atomic():
        Shop.objects.select_for_update().get(pk=shop.pk)
        thread = in_thread(add)
        thread.join(timeout=1)
        assert thread.is_alive(), "l'ajout n'a pas attendu le verrou de la vitrine"
        ShopRealizationFactory(shop=shop, position=29)
    thread.join(timeout=10)
    assert outcome == ["full"]
    assert ShopRealization.objects.filter(shop=shop).count() == 30


def test_simultaneous_additions_never_exceed_thirty():
    shop = almost_full_shop()
    media = [ReadyMediaFactory(owner=shop.owner) for _ in range(4)]
    barrier = threading.Barrier(len(media))
    results: list[str] = []

    def add(item):
        barrier.wait()
        try:
            services.add_realization(shop.owner, shop, item.pk)
            results.append("added")
        except RealizationLimitError:
            results.append("full")
        except Exception as error:  # noqa: BLE001 - remonté dans l'assertion
            results.append(type(error).__name__)

    threads = [in_thread(lambda item=item: add(item)) for item in media]
    for thread in threads:
        thread.join(timeout=10)
    assert sorted(results) == ["added", "full", "full", "full"]
    assert ShopRealization.objects.filter(shop=shop).count() == 30


def visible_gallery(size: int = 3):
    shop = ShopFactory()
    items = [
        ShopRealizationFactory(
            shop=shop, position=position, media_id=ReadyMediaFactory(owner=shop.owner).pk
        )
        for position in range(size)
    ]
    return shop, [item.pk for item in items]


def positions_of(shop) -> list[tuple[int, int]]:
    return list(ShopRealization.objects.filter(shop=shop).values_list("pk", "position"))


def test_a_removal_waits_for_the_writer_holding_the_shop():
    shop, (first, second, third) = visible_gallery()

    with transaction.atomic():
        Shop.objects.select_for_update().get(pk=shop.pk)
        thread = in_thread(lambda: services.remove_realization(shop.owner, shop, second))
        thread.join(timeout=1)
        assert thread.is_alive(), "le retrait n'a pas attendu le verrou de la vitrine"
        ShopRealization.objects.filter(pk=first).delete()
        ShopRealization.objects.filter(shop=shop).update(position=F("position") - 1)
    thread.join(timeout=10)

    assert positions_of(shop) == [(third, 0)]


def test_a_reordering_waits_for_the_writer_holding_the_shop():
    shop, ids = visible_gallery()
    outcome: list[str] = []

    def reorder():
        try:
            services.reorder_realizations(shop.owner, shop, ids[::-1])
            outcome.append("reordered")
        except InvalidOrderError:
            outcome.append("stale")

    with transaction.atomic():
        Shop.objects.select_for_update().get(pk=shop.pk)
        thread = in_thread(reorder)
        thread.join(timeout=1)
        assert thread.is_alive(), "le réordonnancement n'a pas attendu le verrou de la vitrine"
        added = ShopRealizationFactory(
            shop=shop, position=3, media_id=ReadyMediaFactory(owner=shop.owner).pk
        )
    thread.join(timeout=10)

    assert outcome == ["stale"]
    assert positions_of(shop) == [(pk, rank) for rank, pk in enumerate([*ids, added.pk])]
