"""BE-077 : migrations 0008 et 0009, réversibles et sans perte des photos existantes."""

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from apps.shops.models import ShopPhoto

from .factories import ShopFactory, ShopPhotoFactory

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


def test_the_migrations_reverse_and_keep_the_photos(restore):
    shop = ShopFactory()
    photo = ShopPhotoFactory(shop=shop)
    assert index_is_valid() is True

    old = migrate(BEFORE).get_model("shops", "ShopPhoto")
    assert old.objects.get(pk=photo.pk).storage_key == str(photo.media_id)
    assert index_is_valid() is None

    migrate([("shops", "0009_shopphoto_media_unique")])
    assert index_is_valid() is True
    assert ShopPhoto.objects.get(pk=photo.pk).media_id is None  # voir la passation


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
