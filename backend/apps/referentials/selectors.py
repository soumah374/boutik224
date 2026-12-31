from django.contrib.gis.db.models.functions import Distance
from django.contrib.gis.geos import Point
from django.contrib.postgres.search import SearchQuery, SearchVector
from django.db.models import Prefetch, Q, QuerySet

from apps.core.search_text import SEARCH_CONFIG, SearchText

from .errors import ReferenceNotFoundError
from .models import Category, Commune, Quartier, ReferenceModel, Trade


def active_communes() -> QuerySet[Commune]:
    quartiers = Quartier.objects.filter(is_active=True)
    return Commune.objects.filter(is_active=True).prefetch_related(
        Prefetch("quartiers", queryset=quartiers)
    )


def active_categories() -> list[Category]:
    """Racines avec leurs enfants actifs, en une seule requête."""
    rows = list(Category.objects.filter(is_active=True))
    roots = [c for c in rows if c.parent_id is None]
    children: dict[int, list[Category]] = {}
    for c in rows:
        if c.parent_id is not None:
            children.setdefault(c.parent_id, []).append(c)
    for root in roots:
        root.active_children = children.get(root.pk, [])  # type: ignore[attr-defined]
    return roots


def active_trades() -> QuerySet[Trade]:
    return Trade.objects.filter(is_active=True)


def active_quartiers() -> QuerySet[Quartier]:
    return Quartier.objects.filter(is_active=True, commune__is_active=True)


def active_category(code: str) -> Category | None:
    """Catégorie choisissable : active, et sa racine aussi (comme la liste publique)."""
    reachable = Q(parent__isnull=True) | Q(parent__is_active=True)
    return Category.objects.filter(reachable, code=code, is_active=True).first()


# ------------------------------------------------------------- recherche (BE-030)
def category_subtree_ids(category: Category) -> list[int]:
    """La catégorie et, pour une racine, ses sous-catégories."""
    rows = Category.objects.filter(Q(pk=category.pk) | Q(parent_id=category.pk))
    return list(rows.values_list("pk", flat=True))


def _named(model: type[Category] | type[Trade], query: SearchQuery, *fields: str) -> QuerySet:
    texts = [SearchText(field) for field in ("name", *fields)]
    vector = SearchVector(*texts, config=SEARCH_CONFIG)
    return model.objects.annotate(name_vector=vector).filter(name_vector=query)


def matching_category_ids(query: SearchQuery) -> list[int]:
    """Catégories dont le nom répond à la recherche, et les sous-catégories des racines."""
    matched = _named(Category, query).values("pk")
    rows = Category.objects.filter(Q(pk__in=matched) | Q(parent_id__in=matched))
    return list(rows.values_list("pk", flat=True))


def matching_trade_ids(query: SearchQuery) -> QuerySet:
    """Métiers dont le nom ou un synonyme (« plombier ») répond à la recherche. Lu à chaque
    recherche : un changement s'applique aussitôt."""
    return _named(Trade, query, "synonyms").values("pk")


def nearest_commune_id(lat: float, lng: float) -> int | None:
    """Commune active dont le centre est le plus proche (zone des annonces boostées)."""
    rows = Commune.objects.filter(is_active=True, centroid__isnull=False)
    distance = Distance("centroid", Point(lng, lat, srid=4326))
    return rows.order_by(distance, "pk").values_list("pk", flat=True).first()


def active_commune(code: str) -> Commune | None:
    return Commune.objects.filter(code=code, is_active=True).first()


# ------------------------------------------------------------- back-office (BE-062)
MODELS: dict[str, type[ReferenceModel]] = {
    "commune": Commune,
    "quartier": Quartier,
    "category": Category,
    "trade": Trade,
}
_PARENTS = {"quartier": "commune", "category": "parent"}


def items(kind: str, *, is_active: bool | None = None, parent: str | None = None) -> QuerySet:
    """Tous les éléments, inactifs compris. `parent` : commune d'un quartier, racine d'une
    catégorie."""
    rows = MODELS[kind]._default_manager.all()
    if kind in _PARENTS:
        rows = rows.select_related(_PARENTS[kind])
    if is_active is not None:
        rows = rows.filter(is_active=is_active)
    if parent is not None:
        rows = rows.filter(**{f"{_PARENTS[kind]}__code": parent})
    return rows


def item(kind: str, code: str) -> ReferenceModel:
    found = items(kind).filter(code=code).first()
    if found is None:
        raise ReferenceNotFoundError()
    return found


# Nom, dans la réponse de refus, de chaque relation qui retient un référentiel.
_USAGE_NAMES = {
    "referentials.quartier": "quartiers",
    "referentials.category": "subcategories",
    "shops.shop": "shops",
    "listings.listing": "listings",
    "payments.tariff": "tariffs",
    "payments.paymentorder": "payment_orders",
}


def usage(item: ReferenceModel) -> dict[str, int]:
    """Ce qui désigne l'élément, lignes supprimées logiquement comprises. Parcourt les relations
    inverses du modèle : aucune n'est oubliée, et aucun module n'est importé."""
    found: dict[str, int] = {}
    for relation in item._meta.related_objects:
        related = relation.related_model
        count = related._base_manager.filter(**{relation.field.name: item.pk}).count()
        if count:
            label = related._meta.label_lower
            name = _USAGE_NAMES.get(label, label)
            found[name] = found.get(name, 0) + count
    return found


def share_lock_active_commune(code: str) -> Commune | None:
    """Commune active, verrouillée en partage jusqu'à la fin de la transaction de l'appelant : sa
    désactivation attend, et une désactivation en cours est attendue (la ligne est alors relue)."""
    rows = Commune.objects.raw(
        "SELECT id, code, name FROM referentials_commune WHERE code = %s AND is_active FOR SHARE",
        [code],
    )
    return next(iter(rows), None)


def share_lock_commune_is_active(commune_id: int) -> bool:
    """Comme `share_lock_active_commune`, par identifiant et sans écarter la commune désactivée :
    la ligne est verrouillée en partage, puis relue après toute désactivation en cours."""
    rows = Commune.objects.raw(
        "SELECT id, is_active FROM referentials_commune WHERE id = %s FOR SHARE", [commune_id]
    )
    return any(commune.is_active for commune in rows)
