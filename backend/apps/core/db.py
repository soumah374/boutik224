"""Expressions communes aux listes paginées par curseur (recherches d'annonces et de vitrines)."""

from django.db.models import BigIntegerField, Func, Q
from django.db.models.functions import Coalesce


def epoch_us(*fields: str) -> Func:
    """Première date non nulle parmi `fields`, en microsecondes depuis 1970."""
    return Func(
        Coalesce(*fields) if len(fields) > 1 else fields[0],
        template="(EXTRACT(EPOCH FROM %(expressions)s) * 1000000)::bigint",
        output_field=BigIntegerField(),
    )


def after_position(rank: int, key: int, pk: int) -> Q:
    """Lignes qui suivent `(rank, key, pk)` dans l'ordre `search_rank, search_key, -pk`."""
    return (
        Q(search_rank__gt=rank)
        | Q(search_rank=rank, search_key__gt=key)
        | Q(search_rank=rank, search_key=key, pk__lt=pk)
    )
