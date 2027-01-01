"""BE-077 : migrations 0008 et 0009, réversibles et sans perte des photos existantes."""

import threading
import time

import pytest
from django.db import IntegrityError, OperationalError, connection, transaction
from django.db.migrations.executor import MigrationExecutor

from apps.listings.cleanup_services import cleanup_unused_media
from apps.listings.models import Media
from apps.shops import photo_services
from apps.shops.models import ShopPhoto

from .factories import ShopFactory, ShopPhotoFactory
from .test_realizations_concurrency import in_thread

pytestmark = pytest.mark.django_db(transaction=True)

BEFORE = [("shops", "0007_shop_daily_stat")]
INDEX = "uniq_photo_media"


def migrate(targets):
    executor = MigrationExecutor(connection)
    executor.migrate(targets)
    executor.loader.build_graph()
    return executor.loader.project_state(targets).apps


def index_is_valid() -> bool | None:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT i.indisvalid AND i.indisunique FROM pg_index i "
            "JOIN pg_class c ON c.oid = i.indexrelid WHERE c.relname = %s",
            [INDEX],
        )
        row = cursor.fetchone()
    return None if row is None else row[0]


@pytest.fixture
def restore():
    yield
    executor = MigrationExecutor(connection)
    executor.migrate(executor.loader.graph.leaf_nodes())


def roll_back_and_reapply() -> None:
    migrate(BEFORE)
    executor = MigrationExecutor(connection)
    executor.migrate(executor.loader.graph.leaf_nodes("shops"))


def test_the_migrations_reverse_and_keep_the_photos(restore):
    shop = ShopFactory()
    photo = ShopPhotoFactory(shop=shop)
    assert index_is_valid() is True

    old = migrate(BEFORE).get_model("shops", "ShopPhoto")

    assert old.objects.get(pk=photo.pk).storage_key == str(photo.media_id)
    assert index_is_valid() is None


def test_reapplying_after_a_rollback_links_the_photos_again(restore):
    """Sans étape manuelle : ni erreur à l'ajout du même média, ni purge d'une photo utilisée."""
    shop = ShopFactory()
    photo = ShopPhotoFactory(shop=shop)
    free_key = ShopPhoto.objects.create(shop=shop, storage_key=f"shops/{shop.pk}/a.jpg")

    roll_back_and_reapply()

    assert ShopPhoto.objects.get(pk=photo.pk).media_id == photo.media_id
    assert ShopPhoto.objects.get(pk=free_key.pk).media_id is None
    again, created = photo_services.add_photo(shop.owner, shop, photo.media_id)
    assert (again.pk, created) == (photo.pk, False)
    cleanup_unused_media()
    assert Media.objects.get(pk=str(photo.media_id)).unused_since is None


def test_the_unique_index_can_be_replayed_after_an_interrupted_creation(restore):
    """Une création concurrente qui échoue laisse un index invalide, que la relance remplace."""
    shop = ShopFactory()
    media = ShopPhotoFactory(shop=shop).media_id
    old = migrate([("shops", "0008_shopphoto_media")]).get_model("shops", "ShopPhoto")
    twin = old.objects.create(shop_id=shop.pk, storage_key="jumelle", media_id=media)
    with pytest.raises(IntegrityError):
        migrate([("shops", "0009_shopphoto_media_unique")])
    assert index_is_valid() is False

    old.objects.filter(pk=twin.pk).delete()
    migrate([("shops", "0009_shopphoto_media_unique")])

    assert index_is_valid() is True


def test_adding_the_column_gives_up_rather_than_queue_behind_a_long_request(restore):
    migrate(BEFORE)
    locked, release = threading.Event(), threading.Event()

    def long_request():
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("LOCK TABLE shops_shopphoto IN ACCESS SHARE MODE")
            locked.set()
            release.wait(timeout=15)

    thread = in_thread(long_request)
    assert locked.wait(timeout=5)
    started = time.monotonic()
    try:
        with pytest.raises(OperationalError, match="lock timeout"):
            migrate([("shops", "0008_shopphoto_media")])
        assert time.monotonic() - started < 10
    finally:
        release.set()
        thread.join(timeout=10)


@pytest.mark.django_db
def test_the_previous_release_can_still_attach_a_free_key():
    """INSERT sans `media_id`, comme le ferait le code encore en service."""
    shop = ShopFactory()
    with connection.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO shops_shopphoto (shop_id, storage_key, position, created_at) "
            "VALUES (%s, %s, 0, now())",
            [(shop.pk, "shops/1/a.jpg"), (shop.pk, "shops/1/b.jpg")],
        )

    assert list(shop.photos.values_list("media_id", flat=True)) == [None, None]
