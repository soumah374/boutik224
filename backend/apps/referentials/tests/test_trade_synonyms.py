"""BE-030 : synonymes des métiers (noms de personnes de métier), pour la recherche."""

import json
from io import StringIO
from pathlib import Path

import pytest
from django.core.management import call_command
from django.db import connection

from apps.referentials.models import Trade

DATA = Path(__file__).resolve().parents[1] / "data" / "trades.json"


def _rows() -> list[dict]:
    return json.loads(DATA.read_text(encoding="utf-8"))


def _reload() -> None:
    call_command("load_referentials", stdout=StringIO())


def test_every_trade_of_the_file_has_synonyms():
    missing = [row["code"] for row in _rows() if not row.get("synonyms")]

    assert missing == []


def test_load_fills_the_synonyms(loaded):
    stored = dict(Trade.objects.values_list("code", "synonyms"))

    for row in _rows():
        assert stored[row["code"]] == ", ".join(row["synonyms"])


def test_reload_restores_synonyms_without_reactivating(loaded):
    Trade.objects.filter(code="plomberie").update(synonyms="", is_active=False)

    _reload()

    trade = Trade.objects.get(code="plomberie")
    assert "plombier" in trade.synonyms
    assert trade.is_active is False


@pytest.mark.django_db
def test_synonyms_have_a_database_default():
    """Déploiement progressif : la version précédente insère sans la colonne."""
    with connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO referentials_trade (code, name, position, is_active) "
            "VALUES ('ancien', 'Ancien', 0, true) RETURNING synonyms"
        )
        assert cursor.fetchone()[0] == ""


def test_synonyms_are_not_published(api_client, loaded):
    items = api_client.get("/api/v1/ref/trades/").json()

    assert items
    assert all(set(item) == {"code", "name"} for item in items)
