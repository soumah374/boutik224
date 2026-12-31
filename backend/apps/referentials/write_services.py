"""Écritures des référentiels (BE-062). Appelé par le back-office, qui contrôle les droits et
trace la décision.

`code` est mémorisé par d'autres modules et par les clients : il ne change jamais. Les écritures
passent une à une (verrou consultatif), ce qui tient la limite à deux niveaux des catégories.
Le cache public est invalidé par les signaux (`signals.py`), après validation de la transaction.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from django.contrib.gis.geos import Point
from django.db import connection, transaction

from . import selectors
from .errors import (
    CodeTakenError,
    InvalidReferenceError,
    ReferenceInUseError,
    ReferenceNotFoundError,
)
from .models import AdminManagedCode, Category, Commune, ReferenceModel

_LOCK_ID = 224_062

# Un module qui dépend d'un référentiel peut refuser sa désactivation : il s'inscrit ici depuis
# son `AppConfig.ready`, sans que `referentials` l'importe.
DeactivationGuard = Callable[[ReferenceModel], None]
_DEACTIVATION_GUARDS: dict[str, list[DeactivationGuard]] = {}


def register_deactivation_guard(kind: str, guard: DeactivationGuard) -> None:
    """`guard(item)` lève une `DomainError` pour refuser. Appelé ligne verrouillée."""
    _DEACTIVATION_GUARDS.setdefault(kind, []).append(guard)


def deactivation_guards(kind: str) -> list[DeactivationGuard]:
    return list(_DEACTIVATION_GUARDS.get(kind, ()))


@dataclass(frozen=True)
class Write:
    item: ReferenceModel
    before: dict[str, Any] | None
    after: dict[str, Any] | None

    @property
    def changed(self) -> bool:
        return self.before != self.after


def lock_writes() -> None:
    """Dans une transaction : les écritures des référentiels passent une à une."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [_LOCK_ID])


def centroid_of(point: Point | None) -> dict[str, float] | None:
    return None if point is None else {"lat": round(point.y, 6), "lng": round(point.x, 6)}


def snapshot(item: Any) -> dict[str, Any]:
    """État d'un élément, tel que la trace le conserve et que l'API le rend."""
    data = {
        "code": item.code,
        "name": item.name,
        "position": item.position,
        "is_active": item.is_active,
    }
    kind = item._meta.model_name
    if kind in ("commune", "quartier"):
        data["centroid"] = centroid_of(item.centroid)
    if kind == "quartier":
        data["commune"] = item.commune.code
    if kind == "category":
        data["parent"] = None if item.parent is None else item.parent.code
    if kind == "trade":
        data["synonyms"] = item.synonyms
    return data


def _commune(item: Any, code: str) -> Commune:
    """Commune d'un quartier : la sienne, ou une autre active (nouveau choix)."""
    commune = Commune.objects.filter(code=code).first()
    if commune is None or (commune.pk != item.commune_id and not commune.is_active):
        raise InvalidReferenceError("commune", "Commune inconnue ou inactive.")
    return commune


def _parent(item: Category, code: str | None) -> Category | None:
    """Racine d'une catégorie : deux niveaux au plus, sans cycle."""
    if code is None:
        return None
    parent = Category.objects.filter(code=code).first()
    if parent is None or (parent.pk != item.parent_id and not parent.is_active):
        raise InvalidReferenceError("parent", "Catégorie inconnue ou inactive.")
    if parent.parent_id is not None or parent.pk == item.pk:
        raise InvalidReferenceError("parent", "Les catégories sont limitées à deux niveaux.")
    if item.pk is not None and item.children.exists():
        raise InvalidReferenceError("parent", "Cette catégorie a des sous-catégories.")
    return parent


def _assign(item: Any, fields: dict[str, Any]) -> None:
    for name, value in fields.items():
        if name == "commune":
            item.commune = _commune(item, value)
        elif name == "parent":
            item.parent = _parent(item, value)
        elif name == "centroid":
            item.centroid = None if value is None else Point(value[1], value[0], srid=4326)
        else:
            setattr(item, name, value)


def _keep_from_reload(kind: str, code: str) -> None:
    AdminManagedCode.objects.get_or_create(kind=kind, code=code)


@transaction.atomic
def create(kind: str, *, code: str, **fields: Any) -> Write:
    lock_writes()
    model = selectors.MODELS[kind]
    if model._default_manager.filter(code=code).exists():
        raise CodeTakenError()
    item = model(code=code)
    _assign(item, fields)
    item.save()
    _keep_from_reload(kind, code)
    return Write(item, None, snapshot(item))


@transaction.atomic
def update(kind: str, code: str, **fields: Any) -> Write:
    """Modifie les champs fournis ; rien n'est écrit si aucun ne change.

    Désactivation : la ligne est verrouillée AVANT les gardes. Une écriture qui prend le verrou
    partagé (commande de boost) passe entièrement avant, et est comptée, ou après, et voit
    l'élément inactif. `FOR NO KEY UPDATE` : les contrôles de clé étrangère n'attendent pas."""
    lock_writes()
    deactivating = fields.get("is_active") is False
    rows = selectors.items(kind)
    if deactivating:
        rows = rows.select_for_update(of=("self",), no_key=True)
    item = rows.filter(code=code).first()
    if item is None:
        raise ReferenceNotFoundError()
    before = snapshot(item)
    if deactivating and before["is_active"]:
        for guard in deactivation_guards(kind):
            guard(item)
    _assign(item, fields)
    after = snapshot(item)
    if before != after:
        item.save(update_fields=list(fields))
        if set(fields) != {"is_active"}:
            _keep_from_reload(kind, code)
    return Write(item, before, after)


@transaction.atomic
def delete(kind: str, code: str) -> Write:
    """Suppression d'un élément inutilisé.

    La ligne est verrouillée AVANT le comptage : une écriture concurrente qui la désigne attend
    la fin de cette transaction (contrôle de clé étrangère) puis échoue. Sans ce verrou, Django
    effacerait sans rien dire un lien vitrine-métier posé après le comptage."""
    lock_writes()
    item = selectors.items(kind).select_for_update(of=("self",)).filter(code=code).first()
    if item is None:
        raise ReferenceNotFoundError()
    in_use = selectors.usage(item)
    if in_use:
        raise ReferenceInUseError(in_use)
    before = snapshot(item)
    item.delete()
    _keep_from_reload(kind, code)
    return Write(item, before, None)
