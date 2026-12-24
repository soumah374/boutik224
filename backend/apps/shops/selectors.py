"""apps.shops.selectors : lectures."""

from django.db.models import QuerySet

from .models import Shop, ShopRealization


def shops_with_relations() -> QuerySet[Shop]:
    """Vitrines avec leurs relations d'affichage (pas de N+1)."""
    return Shop.objects.select_related("quartier__commune").prefetch_related("trades", "photos")


def get_shop(shop_id: int) -> Shop | None:
    return shops_with_relations().filter(pk=shop_id).first()


def get_shop_of(owner_id: int) -> Shop | None:
    return shops_with_relations().filter(owner_id=owner_id).first()


def get_shop_row(shop_id: int) -> Shop | None:
    """La vitrine seule, sans relations (galerie)."""
    return Shop.objects.filter(pk=shop_id).first()


def realizations_of(shop_id: int) -> QuerySet[ShopRealization]:
    return ShopRealization.objects.filter(shop_id=shop_id).order_by("position", "id")
