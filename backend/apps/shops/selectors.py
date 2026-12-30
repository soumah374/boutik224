"""apps.shops.selectors : lectures."""

import uuid
from collections.abc import Sequence

from django.contrib.postgres.search import SearchQuery
from django.db.models import Exists, OuterRef, Q, QuerySet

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
    used = ShopRealization.objects.filter(media_id__in=media_ids)
    return set(used.values_list("media_id", flat=True))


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
