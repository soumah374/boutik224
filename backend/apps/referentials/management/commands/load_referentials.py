"""Charge (ou met à jour) les référentiels depuis apps/referentials/data/*.json.

Idempotent : chaque entrée est identifiée par son `code` (update_or_create), donc rejouable
sans doublon et sans changer les identifiants. Ne supprime rien.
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
    return {"name": row["name"], "position": row["position"], "is_active": True}


class Command(BaseCommand):
    help = "Charge les communes, quartiers, catégories et métiers (rejouable)."

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        for row in _read("communes.json"):
            commune, _ = Commune.objects.update_or_create(
                code=row["code"], defaults={**_base(row), "centroid": _point(row)}
            )
            for q in row["quartiers"]:
                Quartier.objects.update_or_create(
                    code=q["code"],
                    defaults={**_base(q), "commune": commune, "centroid": _point(q)},
                )
        for row in _read("categories.json"):
            root, _ = Category.objects.update_or_create(
                code=row["code"], defaults={**_base(row), "parent": None}
            )
            for child in row["children"]:
                Category.objects.update_or_create(
                    code=child["code"], defaults={**_base(child), "parent": root}
                )
        for row in _read("trades.json"):
            Trade.objects.update_or_create(code=row["code"], defaults=_base(row))
        self.stdout.write(
            f"Référentiels chargés : {Commune.objects.count()} communes, "
            f"{Quartier.objects.count()} quartiers, {Category.objects.count()} catégories, "
            f"{Trade.objects.count()} métiers."
        )
