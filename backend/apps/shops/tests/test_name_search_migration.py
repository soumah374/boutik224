"""BE-076 : index de la recherche par nom, créé sans bloquer les écritures, réversible."""

from io import StringIO

import pytest
from django.core.management import call_command
from django.db import connection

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


@pytest.mark.django_db
@pytest.mark.parametrize("backwards", [False, True])
def test_index_neither_blocks_writes_nor_queues_behind_a_long_query(backwards):
    sql = _sql("0012", backwards=backwards)

    assert "INDEX CONCURRENTLY" in sql
    assert "SET lock_timeout" in sql
    assert "RESET lock_timeout" in sql


@pytest.mark.django_db(transaction=True)
def test_migrations_go_back_and_forth():
    assert _index_is_valid() is True
    try:
        call_command("migrate", "shops", "0010", verbosity=0)
        assert _index_is_valid() is None
        with connection.cursor() as cursor:
            cursor.execute("SELECT to_regproc('boutik_name_key')")
            assert cursor.fetchone()[0] is None
    finally:
        call_command("migrate", "shops", verbosity=0)
    assert _index_is_valid() is True
