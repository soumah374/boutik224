"""La limite de 30 tient sous concurrence : écritures sérialisées par le verrou de la vitrine."""

import threading

import pytest
from django.db import connection, transaction

from apps.listings.tests.factories import ReadyMediaFactory
from apps.shops import services
from apps.shops.errors import RealizationLimitError
from apps.shops.models import Shop, ShopRealization

from .factories import ShopFactory, ShopRealizationFactory

pytestmark = pytest.mark.django_db(transaction=True)


def almost_full_shop(count: int = 29) -> Shop:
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
