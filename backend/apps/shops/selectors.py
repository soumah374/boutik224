"""apps.shops.selectors : lectures."""

import sys
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise
from typing import Any

from django.contrib.postgres.search import SearchQuery
from django.db.models import BooleanField, Count, Exists, ExpressionWrapper, OuterRef, Q, QuerySet

from apps.referentials import selectors as ref_selectors

from .models import Shop, ShopPhoto, ShopRealization


def shops_with_relations() -> QuerySet[Shop]:
    """Vitrines avec leurs relations d'affichage (pas de N+1)."""
    rows = Shop.objects.select_related("quartier__commune", "owner").defer(*Shop.OWNER_DEFERRED)
    return rows.prefetch_related("trades", "photos")


def public_shops() -> QuerySet[Shop]:
    """La règle de `Shop.is_public`, exprimée en requête."""
    return Shop.objects.filter(status=Shop.Status.ACTIVE, owner__is_active=True)


def get_shop(shop_id: int) -> Shop | None:
    return shops_with_relations().filter(pk=shop_id).first()


def get_shop_of(owner_id: int) -> Shop | None:
    return shops_with_relations().filter(owner_id=owner_id).first()


def get_shop_row(shop_id: int) -> Shop | None:
    """La vitrine seule, sans relations (galerie)."""
    rows = Shop.objects.select_related("owner").defer(*Shop.OWNER_DEFERRED)
    return rows.filter(pk=shop_id).first()


def summary_shops(shop_ids: Sequence[int]) -> QuerySet[Shop]:
    return (
        Shop.objects.filter(pk__in=shop_ids)
        .select_related("quartier__commune")
        .prefetch_related("trades")
    )


def matching_shop_ids(query: SearchQuery) -> list[int]:
    """Vitrines publiques dont le nom ou un métier répond à la recherche (deux branches réunies :
    celle du nom garde son index)."""
    active = public_shops().values_list("pk", flat=True)
    by_name = active.filter(search_vector=query)
    by_trade = active.filter(trades__in=ref_selectors.matching_trade_ids(query))
    return list(by_name.union(by_trade))


def realizations_of(shop_id: int) -> QuerySet[ShopRealization]:
    return ShopRealization.objects.filter(shop_id=shop_id).order_by("position", "id")


def media_ids_in_use(media_ids: Sequence[uuid.UUID]) -> set[uuid.UUID]:
    """Médias d'une réalisation ou d'une photo de vitrine."""
    used = ShopRealization.objects.filter(media_id__in=media_ids)
    photos = ShopPhoto.objects.filter(media_id__in=media_ids)
    return set(
        used.values_list("media_id", flat=True).union(photos.values_list("media_id", flat=True))
    )


def shops_left_to_erase() -> QuerySet[Shop]:
    """Vitrines d'un compte anonymisé qui ne sont pas fermées ou gardent une donnée (BE-015-a)."""
    leftover = (
        ~Q(status=Shop.Status.CLOSED)
        | ~Q(name="")
        | ~Q(description="")
        | ~Q(phone="")
        | ~Q(whatsapp_phone="")
        | ~Q(opening_hours={})
        | Q(quartier__isnull=False)
        | Q(location__isnull=False)
        | Q(Exists(Shop.trades.through.objects.filter(shop_id=OuterRef("pk"))))
        | Q(Exists(ShopPhoto.objects.filter(shop_id=OuterRef("pk"))))
        | Q(Exists(ShopRealization.objects.filter(shop_id=OuterRef("pk"))))
    )
    return Shop.objects.filter(leftover, owner__anonymized_at__isnull=False)


@dataclass(frozen=True)
class ProActivity:
    active_pros: int
    retained: int  # actifs de la période précédente encore actifs sur celle-ci
    active_before: int  # actifs de la période précédente

    @property
    def retention(self) -> float | None:
        return round(self.retained / self.active_before, 4) if self.active_before else None


def pro_activity(
    activity: Sequence[Sequence[QuerySet[Any, int]]],
) -> tuple[int, list[ProActivity]]:
    """Vitrines actives aujourd'hui, et pros actifs par période. En une requête.

    `activity` : de la période affichée à la plus ancienne, les sous-requêtes d'identifiants des
    vitrines qui ont eu une activité ; une de plus que de périodes rendues, pour la rétention.
    Même règle pour toutes les périodes : l'activité prouve que la vitrine était ouverte alors,
    même fermée, suspendue ou désactivée depuis. Elle est en revanche perdue pour la rétention
    de la période affichée, qui ne retient que les vitrines encore publiques. L'équipe interne
    est à part.
    """
    public = Q(status=Shop.Status.ACTIVE, owner__is_active=True)
    flags = {"public": ExpressionWrapper(public, output_field=BooleanField())}
    for index, sources in enumerate(activity):
        found = Q(pk__in=sources[0])
        for source in sources[1:]:
            found |= Q(pk__in=source)
        flags[f"active{index}"] = ExpressionWrapper(found, output_field=BooleanField())
    # Un drapeau par vitrine, puis un compte des drapeaux. La tranche n'écarte aucune ligne : elle
    # empêche PostgreSQL de recopier chaque sous-requête dans chacun des comptes, qui la
    # reliraient à chaque fois (mesuré : 14 lectures au lieu de 6).
    counts = {"total_public": Count("pk", filter=Q(public=True))}
    for index in range(len(activity)):
        counts[f"total_active{index}"] = Count("pk", filter=Q(**{f"active{index}": True}))
    for index, (after, before) in enumerate(pairwise(range(len(activity)))):
        retained = Q(**{f"active{after}": True, f"active{before}": True})
        if index == 0:
            retained &= Q(public=True)
        counts[f"total_retained{index}"] = Count("pk", filter=retained)
    platform = Shop.objects.filter(owner__is_staff=False, owner__is_superuser=False)
    rows = platform.annotate(**flags).values(*flags)
    totals = rows[: sys.maxsize].aggregate(**counts)
    return totals["total_public"], [
        ProActivity(
            totals[f"total_active{i}"],
            totals[f"total_retained{i}"],
            totals[f"total_active{i + 1}"],
        )
        for i in range(len(activity) - 1)
    ]
