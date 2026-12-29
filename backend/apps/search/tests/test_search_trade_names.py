"""BE-030 : « plombier » trouve les vitrines du métier « Plomberie »."""

import json
from io import StringIO
from pathlib import Path

import pytest
from django.core.management import call_command

from apps.referentials.models import Trade

from .helpers import ids, publish, shop

pytestmark = pytest.mark.django_db

TRADES = Path(__file__).resolve().parents[2] / "referentials" / "data" / "trades.json"


@pytest.fixture
def referentials():
    call_command("load_referentials", stdout=StringIO())


def _of_trade(code: str) -> int:
    return publish(title="Offre", shop=shop(trades=[Trade.objects.get(code=code)])).pk


@pytest.mark.parametrize(
    ("query", "code"),
    [
        ("plombier", "plomberie"),
        ("Plombiers", "plomberie"),
        ("electricien", "electricite-batiment"),
        ("Électricienne", "electricite-batiment"),
        ("maçon", "maconnerie"),
        ("macon", "maconnerie"),
        ("coiffeuse", "coiffure"),
        ("coiffeur", "coiffure"),
        ("mécano", "mecanique-auto"),
        ("mecano", "mecanique-moto"),
    ],
)
def test_a_person_name_finds_the_shops_of_the_trade(api_client, referentials, query, code):
    found = _of_trade(code)
    _of_trade("carrelage")

    assert ids(api_client, q=query) == [found]


def test_every_synonym_of_the_file_finds_its_trade(api_client, referentials):
    rows = json.loads(TRADES.read_text(encoding="utf-8"))
    listings = {row["code"]: _of_trade(row["code"]) for row in rows}

    for row in rows:
        for synonym in row.get("synonyms", []):
            assert listings[row["code"]] in ids(api_client, q=synonym), (row["code"], synonym)


def test_changed_synonyms_and_shop_trades_apply_at_once(api_client, referentials):
    listing = publish(title="Offre", shop=shop())
    assert ids(api_client, q="puisatier") == []

    Trade.objects.filter(code="plomberie").update(synonyms="puisatier")
    assert ids(api_client, q="puisatier") == []
    current = listing.shop
    current.trades.set([Trade.objects.get(code="plomberie")])

    assert ids(api_client, q="puisatier") == [listing.pk]
    current.trades.clear()
    assert ids(api_client, q="puisatier") == []
