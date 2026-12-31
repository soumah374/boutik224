"""Charge (ou met à jour) les référentiels depuis apps/referentials/data/*.json.

Idempotent : chaque entrée est identifiée par son `code` (update_or_create), donc rejouable
sans doublon et sans changer les identifiants. Ne supprime rien et ne modifie jamais
`is_active` d'un élément existant (un nouvel élément est créé actif). Un élément créé, corrigé ou
supprimé au back-office (`AdminManagedCode`) n'est ni réécrit ni recréé.
"""

import json
from pathlib import Path
from typing import Any

from django.contrib.gis.geos import Point
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.referentials import write_services
from apps.referentials.models import AdminManagedCode, Category, Commune, Quartier, Trade

DATA_DIR = Path(__file__).resolve().parents[2] / "data"


def _read(name: str) -> list[dict[str, Any]]:
    with (DATA_DIR / name).open(encoding="utf-8") as fh:
        return json.load(fh)


def _point(row: dict[str, Any]) -> Point:
    return Point(row["lng"], row["lat"], srid=4326)


def _base(row: dict[str, Any]) -> dict[str, Any]:
    return {"name": row["name"], "position": row["position"]}


def _upsert(managed: set[tuple[str, str]], model: Any, code: str, **fields: Any) -> Any:
    """Crée actif, met à jour sans jamais toucher is_active (désactivation = décision admin).
    Élément tenu par le back-office : rendu tel quel, None s'il a été supprimé."""
    if (model._meta.model_name, code) in managed:
        return model.objects.filter(code=code).first()
    obj, _ = model.objects.update_or_create(
        code=code, defaults=fields, create_defaults={**fields, "is_active": True}
    )
    return obj


class Command(BaseCommand):
    help = "Charge les communes, quartiers, catégories et métiers (rejouable)."

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        write_services.lock_writes()  # pas d'écriture du back-office pendant le chargement
        managed = set(AdminManagedCode.objects.values_list("kind", "code"))
        self._load_places(managed)
        self._load_categories(managed)
        for row in _read("trades.json"):
            synonyms = ", ".join(row["synonyms"])
            _upsert(managed, Trade, row["code"], **_base(row), synonyms=synonyms)
        self.stdout.write(
            f"Référentiels chargés : {Commune.objects.count()} communes, "
            f"{Quartier.objects.count()} quartiers, {Category.objects.count()} catégories, "
            f"{Trade.objects.count()} métiers."
        )

    def _load_places(self, managed: set[tuple[str, str]]) -> None:
        for row in _read("communes.json"):
            fields = {**_base(row), "centroid": _point(row)}
            commune = _upsert(managed, Commune, row["code"], **fields)
            if commune is None:  # supprimée au back-office : ses quartiers aussi restent absents
                continue
            for q in row["quartiers"]:
                fields = {**_base(q), "commune": commune, "centroid": _point(q)}
                _upsert(managed, Quartier, q["code"], **fields)

    def _load_categories(self, managed: set[tuple[str, str]]) -> None:
        for row in _read("categories.json"):
            root = _upsert(managed, Category, row["code"], **_base(row), parent=None)
            if root is None or root.parent_id is not None:  # supprimée, ou devenue sous-catégorie
                continue
            for child in row["children"]:
                _upsert(managed, Category, child["code"], **_base(child), parent=root)
