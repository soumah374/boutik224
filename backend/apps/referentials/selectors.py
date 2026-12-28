from django.db.models import Prefetch, Q, QuerySet

from .models import Category, Commune, Quartier, Trade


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


def active_commune(code: str) -> Commune | None:
    return Commune.objects.filter(code=code, is_active=True).first()
