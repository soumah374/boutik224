"""BE-076 : colonne et index de la recherche par nom, posés sans bloquer les écritures."""

from io import StringIO

import pytest
from django.core.management import call_command
from django.db import connection

from apps.shops.models import Shop
from apps.shops.tests.factories import ShopFactory

INDEX = "shop_name_trgm_idx"


def _sql(name: str, **options) -> str:
    out = StringIO()
    call_command("sqlmigrate", "shops", name, stdout=out, **options)
    return out.getvalue()


def _index_is_valid() -> bool | None:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT indisvalid FROM pg_index WHERE indexrelid = to_regclass(%s)", [INDEX]
        )
        row = cursor.fetchone()
    return None if row is None else row[0]


def _key(shop: Shop) -> str | None:
    return Shop.objects.values_list("name_key", flat=True).get(pk=shop.pk)


@pytest.mark.django_db
def test_the_compared_name_follows_every_write_of_the_name():
    """Tenu par la base : ni `update()` ni la version précédente de l'API ne l'oublient."""
    shop = ShopFactory(name="L'Étoile")
    assert _key(shop) == "l etoile"

    shop.name = "Chez Fatou"
    shop.save(update_fields=["name", "updated_at"])
    assert _key(shop) == "chez fatou"

    Shop.objects.filter(pk=shop.pk).update(name="")
    assert _key(shop) == ""

    Shop.objects.filter(pk=shop.pk).update(name="Salon", name_key="autre")
    assert _key(shop) == "salon"

    shop.refresh_from_db()
    shop.name_key = None
    shop.save()
    assert _key(shop) == "salon"


@pytest.mark.django_db
@pytest.mark.parametrize("name", ["0011", "0012"])
def test_no_migration_rewrites_or_queues_behind_a_long_query(name):
    sql = _sql(name)

    assert "lock_timeout" in sql
    assert "GENERATED" not in sql


@pytest.mark.django_db
@pytest.mark.parametrize("backwards", [False, True])
def test_index_neither_blocks_writes_nor_queues_behind_a_long_query(backwards):
    sql = _sql("0013", backwards=backwards)

    assert "INDEX CONCURRENTLY" in sql
    assert "SET lock_timeout" in sql
    assert "RESET lock_timeout" in sql


@pytest.mark.django_db(transaction=True)
def test_migrations_go_back_and_forth_and_fill_existing_shops():
    assert _index_is_valid() is True
    try:
        call_command("migrate", "shops", "0010", verbosity=0)
        assert _index_is_valid() is None
        with connection.cursor() as cursor:
            cursor.execute("SELECT to_regproc('boutik_name_key')")
            assert cursor.fetchone()[0] is None
        call_command("migrate", "shops", "0011", verbosity=0)
        shop = ShopFactory(name="Écrite avant la reprise")
        with connection.cursor() as cursor:
            # Comme les lignes d'avant la migration : sans forme comparée.
            cursor.execute("ALTER TABLE shops_shop DISABLE TRIGGER shop_name_key_tg")
            cursor.execute("UPDATE shops_shop SET name_key = NULL")
            cursor.execute("ALTER TABLE shops_shop ENABLE TRIGGER shop_name_key_tg")
    finally:
        call_command("migrate", "shops", verbosity=0)
    assert _index_is_valid() is True
    assert _key(shop) == "ecrite avant la reprise"
