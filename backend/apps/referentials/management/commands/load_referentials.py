"""Charge (ou met à jour) les référentiels depuis apps/referentials/data/*.json.

Idempotent : chaque entrée est identifiée par son `code` (update_or_create), donc rejouable
sans doublon et sans changer les identifiants. Ne supprime rien et ne modifie jamais
`is_active` d'un élément existant (un nouvel élément est créé actif).
"""

import json
from pathlib import Path
from typing import Any

from django.contrib.gis.geos import Point
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.referentials.models import Category, Commune, Quartier, Trade

DATA_DIR = Path(__file__).resolve().parents[2] / "data"


def _read(name: str) -> list[dict[str, Any]]:
    with (DATA_DIR / name).open(encoding="utf-8") as fh:
        return json.load(fh)


def _point(row: dict[str, Any]) -> Point:
    return Point(row["lng"], row["lat"], srid=4326)


def _base(row: dict[str, Any]) -> dict[str, Any]:
    return {"name": row["name"], "position": row["position"]}


def _upsert(model: Any, code: str, **fields: Any) -> Any:
    """Crée actif, met à jour sans jamais toucher is_active (désactivation = décision admin)."""
    obj, _ = model.objects.update_or_create(
        code=code, defaults=fields, create_defaults={**fields, "is_active": True}
    )
    return obj


class Command(BaseCommand):
    help = "Charge les communes, quartiers, catégories et métiers (rejouable)."

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        for row in _read("communes.json"):
            commune = _upsert(Commune, row["code"], **_base(row), centroid=_point(row))
            for q in row["quartiers"]:
                _upsert(Quartier, q["code"], **_base(q), commune=commune, centroid=_point(q))
        for row in _read("categories.json"):
            root = _upsert(Category, row["code"], **_base(row), parent=None)
            for child in row["children"]:
                _upsert(Category, child["code"], **_base(child), parent=root)
        for row in _read("trades.json"):
            synonyms = ", ".join(row["synonyms"])
            _upsert(Trade, row["code"], **_base(row), synonyms=synonyms)
        self.stdout.write(
            f"Référentiels chargés : {Commune.objects.count()} communes, "
            f"{Quartier.objects.count()} quartiers, {Category.objects.count()} catégories, "
            f"{Trade.objects.count()} métiers."
        )
