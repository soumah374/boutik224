"""BE-077 : les règles des photos tiennent sous concurrence (verrou de la vitrine et du média)."""

import threading
from datetime import timedelta

import pytest
from django.db import transaction
from django.utils import timezone

from apps.listings.cleanup_services import purge_unused
from apps.listings.models import Media
from apps.listings.tests.factories import ReadyMediaFactory
from apps.shops import photo_services, services
from apps.shops.errors import (
    MediaUnknownError,
    NotShopOwnerError,
    PhotoLimitError,
    ShopIncompleteError,
)
from apps.shops.models import Shop

from .factories import ActiveShopFactory, ShopFactory, ShopPhotoFactory
from .helpers import give_photo
from .test_realizations_concurrency import in_thread

pytestmark = pytest.mark.django_db(transaction=True)


def together(*works) -> list[str]:
    barrier = threading.Barrier(len(works))
    results: list[str] = []

    def run(work):
        barrier.wait()
        try:
            work()
            results.append("done")
        except (PhotoLimitError, ShopIncompleteError) as error:
            results.append(error.code)
        except Exception as error:  # noqa: BLE001 - remonté dans l'assertion
            results.append(type(error).__name__)

    threads = [in_thread(lambda work=work: run(work)) for work in works]
    for thread in threads:
        thread.join(timeout=10)
    return sorted(results)


def test_simultaneous_additions_never_exceed_ten():
    shop = ShopFactory()
    for _ in range(9):
        give_photo(shop)
    media = [ReadyMediaFactory(owner=shop.owner) for _ in range(4)]

    results = together(
        *[lambda item=item: photo_services.add_photo(shop.owner, shop, item.pk) for item in media]
    )

    assert results == ["done", "photo_limit", "photo_limit", "photo_limit"]
    assert shop.photos.count() == 10


def test_removing_the_two_last_photos_at_once_keeps_one():
    shop = ActiveShopFactory()
    give_photo(shop)
    ids = list(shop.photos.values_list("pk", flat=True))

    results = together(
        *[lambda pk=pk: photo_services.remove_photo(shop.owner, shop, pk) for pk in ids]
    )

    assert results == ["done", "shop_incomplete"]
    assert shop.photos.count() == 1


def test_an_activation_waits_for_the_removal_of_the_last_photo():
    shop = ActiveShopFactory()
    Shop.objects.filter(pk=shop.pk).update(status=Shop.Status.PHONE_VERIFIED)
    photo = shop.photos.get()
    results: list[str] = []

    def activate():
        try:
            services.activate_shop(shop.owner, shop)
            results.append("active")
        except ShopIncompleteError as error:
            results.append(error.code)

    with transaction.atomic():
        photo_services.remove_photo(shop.owner, shop, photo.pk)
        thread = in_thread(activate)
        thread.join(timeout=1)
        assert thread.is_alive(), "l'activation n'a pas attendu le retrait"
    thread.join(timeout=10)

    assert results == ["shop_incomplete"]
    assert Shop.objects.get(pk=shop.pk).status == Shop.Status.PHONE_VERIFIED


def test_an_addition_waits_for_the_writer_holding_the_shop():
    """Verrou compatible avec les clés étrangères (`no_key`) : seul celui de l'ajout attend."""
    shop = ShopFactory()
    for _ in range(9):
        give_photo(shop)
    media = ReadyMediaFactory(owner=shop.owner)
    results: list[str] = []

    def add():
        try:
            photo_services.add_photo(shop.owner, shop, media.pk)
            results.append("added")
        except PhotoLimitError as error:
            results.append(error.code)

    with transaction.atomic():
        Shop.objects.select_for_update(no_key=True).get(pk=shop.pk)
        thread = in_thread(add)
        thread.join(timeout=1)
        assert thread.is_alive(), "l'ajout n'a pas attendu le verrou de la vitrine"
        ShopPhotoFactory(shop=shop, position=9)
    thread.join(timeout=10)

    assert results == ["photo_limit"]


def test_the_service_itself_refuses_another_account():
    shop = ActiveShopFactory()
    other = ShopFactory().owner
    media = ReadyMediaFactory(owner=other)

    with pytest.raises(NotShopOwnerError):
        photo_services.add_photo(other, shop, media.pk)


def test_a_media_being_attached_is_not_purged():
    shop = ShopFactory()
    media = ReadyMediaFactory(owner=shop.owner)
    Media.objects.filter(pk=media.pk).update(unused_since=timezone.now() - timedelta(days=30))
    purged: list[bool] = []

    with transaction.atomic():
        photo_services.add_photo(shop.owner, shop, media.pk)
        thread = in_thread(lambda: purged.append(purge_unused(media.pk, before=timezone.now())))
        thread.join(timeout=1)
        assert thread.is_alive(), "la purge n'a pas attendu le rattachement"
    thread.join(timeout=10)

    assert purged == [False]
    assert Media.objects.get(pk=media.pk).status == Media.Status.READY


def test_a_media_being_purged_cannot_be_attached():
    shop = ShopFactory()
    media = ReadyMediaFactory(owner=shop.owner)
    results: list[str] = []

    def attach():
        try:
            photo_services.add_photo(shop.owner, shop, media.pk)
            results.append("done")
        except MediaUnknownError as error:
            results.append(error.code)

    with transaction.atomic():
        locked = Media.objects.select_for_update().get(pk=media.pk)
        thread = in_thread(attach)
        thread.join(timeout=1)
        assert thread.is_alive(), "le rattachement n'a pas attendu le verrou du média"
        locked.transition_to(Media.Status.DELETED)
    thread.join(timeout=10)

    assert results == ["media_not_found"]
    assert not shop.photos.exists()
