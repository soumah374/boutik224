"""apps.shops.selectors : lectures."""

from django.db.models import QuerySet

from .models import Shop


def shops_with_relations() -> QuerySet[Shop]:
    """Vitrines avec leurs relations d'affichage (pas de N+1)."""
    return Shop.objects.select_related("quartier__commune").prefetch_related("trades", "photos")


def get_shop(shop_id: int) -> Shop | None:
    return shops_with_relations().filter(pk=shop_id).first()


def get_shop_of(owner_id: int) -> Shop | None:
    return shops_with_relations().filter(owner_id=owner_id).first()
