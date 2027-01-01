"""BE-077 : le fichier d'une photo de vitrine suit le sort de la photo (nettoyage, compte)."""

from datetime import UTC, datetime, timedelta

import pytest
from freezegun import freeze_time

from apps.accounts.services import anonymize_account
from apps.listings import listing_services
from apps.listings.cleanup_services import cleanup_unused_media
from apps.listings.models import Media
from apps.listings.services import purge_user_media
from apps.listings.tests.conftest import s3  # noqa: F401 - fixture du S3 simulé
from apps.listings.tests.test_purge_isolation import keys_of, listed, media_with_objects
from apps.shops import photo_services, services
from apps.shops.models import ShopPhoto

from .factories import ActiveShopFactory, ShopFactory

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("s3")]

START = datetime(2026, 3, 1, 12, 0, tzinfo=UTC)


def run(**delta) -> None:
    with freeze_time(START + timedelta(**delta)):
        cleanup_unused_media()


def purged(media: Media) -> bool:
    media.refresh_from_db()
    gone = not keys_of(media) & listed()
    assert gone == (media.status == "deleted" and media.purged_at is not None)
    return gone


@pytest.fixture
def shop():
    return ShopFactory()


@pytest.fixture
def media(shop):
    with freeze_time(START):
        return media_with_objects(shop.owner, 0)


def attach(shop, media) -> ShopPhoto:
    return photo_services.add_photo(shop.owner, shop, media.pk)[0]


def test_a_shop_photo_is_never_cleaned_up(shop, media):
    attach(shop, media)

    run(days=1)
    run(days=30)

    assert not purged(media)


def test_a_removed_photo_is_deleted_after_seven_days(shop, media):
    photo = attach(shop, media)
    run(days=30)
    photo_services.remove_photo(shop.owner, shop, photo.pk)

    run(days=30, hours=1)  # constat : plus utilisée
    run(days=37)
    assert not purged(media)
    run(days=37, hours=1)

    assert purged(media)


def test_attaching_restarts_the_delay(shop, media):
    run()  # envoyée mais pas encore rattachée : datée
    photo = attach(shop, media)
    media.refresh_from_db()
    assert media.unused_since is None

    photo_services.remove_photo(shop.owner, shop, photo.pk)
    run(days=8)

    assert not purged(media)


@pytest.mark.parametrize("other", ["gallery", "listing"])
def test_a_media_also_used_elsewhere_survives_the_removal(media, shop, other):
    if other == "gallery":
        services.add_realization(shop.owner, shop, media.pk)
    else:
        listing_services.create_listing(
            shop.owner, kind="service", title="Coiffure", photos=[media.pk]
        )
    photo = attach(shop, media)
    photo_services.remove_photo(shop.owner, shop, photo.pk)

    run(days=1)
    run(days=30)

    assert not purged(media)


def test_a_media_removed_from_the_gallery_but_kept_as_a_photo_survives(shop, media):
    item = services.add_realization(shop.owner, shop, media.pk)[0]
    attach(shop, media)
    services.remove_realization(shop.owner, shop, item.pk)

    run(days=1)
    run(days=30)

    assert not purged(media)


def test_deleting_the_account_erases_the_photos_and_their_files():
    shop = ActiveShopFactory()
    media = media_with_objects(shop.owner, 0)
    attach(shop, media)

    anonymize_account(shop.owner)
    purge_user_media(shop.owner_id)

    assert not ShopPhoto.objects.filter(shop=shop).exists()
    assert purged(media)
