"""BE-076 : requêtes bornées et index utilisé (mesure sur 20 000 vitrines au handoff)."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.accounts.tests.factories import ProUserFactory
from apps.shops.models import Shop

from .shop_helpers import named, search

pytestmark = pytest.mark.django_db


def _count(client, **params) -> int:
    with CaptureQueriesContext(connection) as queries:
        assert search(client, **params).status_code == 200
    return len(queries)


@pytest.mark.parametrize("params", [{"q": "fatou"}, {}])
def test_query_count_does_not_depend_on_the_number_of_results(api_client, params):
    named("Chez Fatou")
    one = _count(api_client, **params)

    for n in range(4):
        named(f"Fatou {n}")

    assert _count(api_client, **params) == one
    assert one <= 10


def test_name_search_uses_the_trigram_index(api_client):
    """Sur un volume suffisant, avec la requête même de l'API. Vitrines insérées en masse, sans
    passer par la machine d'états ; l'index est reconstruit pour que PostgreSQL en connaisse la
    taille, ce que `VACUUM` fait en service et qu'une transaction de test ne permet pas."""
    owner = ProUserFactory(verified=True)
    Shop.objects.create(owner=owner, name="Wontanara", status="active")
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT string_agg(quote_ident(column_name), ', ') FROM information_schema.columns "
            "WHERE table_name = 'accounts_user' AND column_name NOT IN ('id', 'phone_hash')"
        )
        columns = cursor.fetchone()[0]
        cursor.execute(
            f"INSERT INTO accounts_user ({columns}, phone_hash) "  # noqa: S608
            f"SELECT {columns}, md5(n::text) FROM accounts_user, generate_series(1, 20000) n "
            "WHERE id = %s",
            [owner.pk],
        )
    Shop.objects.bulk_create(
        Shop(owner_id=pk, name=f"Atelier {pk}", status="active", short_code=f"{pk:08d}")
        for pk in type(owner).objects.exclude(pk=owner.pk).values_list("pk", flat=True)
    )
    with connection.cursor() as cursor:
        cursor.execute("REINDEX INDEX shop_name_trgm_idx")
        cursor.execute("ANALYZE accounts_user, shops_shop")
    with CaptureQueriesContext(connection) as queries:
        assert len(search(api_client, q="wontanara").json()["results"]) == 1
    (sql,) = [q["sql"] for q in queries.captured_queries if '"search_rank"' in q["sql"]]
    with connection.cursor() as cursor:
        cursor.execute(f"EXPLAIN {sql.replace('%', '%%')}", [])
        plan = "\n".join(row[0] for row in cursor.fetchall())

    assert "shop_name_trgm_idx" in plan, plan


@pytest.mark.parametrize(
    "typed", ["ﷺ" * 100, " ".join(f"{letter}x" for letter in "abcdefghijklmnopqrstuvwxyzabcdefg")]
)
def test_the_cost_of_a_query_stays_bounded(api_client, typed):
    """Cent caractères peuvent en donner bien plus une fois décomposés, ou trente-trois mots."""
    with CaptureQueriesContext(connection) as queries:
        assert search(api_client, q=typed).status_code == 200

    assert max(len(query["sql"]) for query in queries.captured_queries) < 12_000
