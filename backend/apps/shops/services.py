"""Logique métier de la vitrine : création, modification, états, photos."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from django.contrib.gis.geos import Point
from django.db import IntegrityError, transaction

from apps.accounts.models import User
from apps.core.outbox import publish_event
from apps.referentials.models import Quartier, Trade

from .errors import (
    InvalidShopTransitionError,
    NotProfessionalError,
    NotShopOwnerError,
    PhotoLimitError,
    ShopAlreadyExistsError,
    ShopIncompleteError,
)
from .models import Shop, ShopPhoto

MAX_PHOTOS = 10
_UNSET: Any = object()  # distingue « non fourni » de « effacer » (None)


def _point(lat_lng: tuple[float, float] | None) -> Point | None:
    return None if lat_lng is None else Point(lat_lng[1], lat_lng[0], srid=4326)


def _lock(shop: Shop) -> Shop:
    return Shop.objects.select_for_update().select_related("owner").get(pk=shop.pk)


def _ensure_owner(actor: User, shop: Shop) -> None:
    if shop.owner_id != actor.pk:
        raise NotShopOwnerError()


def _change_status(shop: Shop, target: str) -> None:
    previous = shop.status
    shop.transition_to(target)
    publish_event("shop.status_changed", {"shop_id": shop.pk, "from": previous, "to": str(target)})


@transaction.atomic
def create_shop(
    owner: User,
    *,
    name: str,
    trades: Sequence[Trade] = (),
    quartier: Quartier | None = None,
    location: tuple[float, float] | None = None,
    opening_hours: dict[str, Any] | None = None,
    phone: str = "",
    whatsapp_phone: str = "",
) -> Shop:
    """Crée la vitrine du professionnel ; elle passe à « numéro vérifié » si son numéro l'est."""
    if owner.role != User.Role.PRO:
        raise NotProfessionalError()
    try:
        with transaction.atomic():
            shop = Shop.objects.create(
                owner=owner,
                name=name,
                quartier=quartier,
                location=_point(location),
                opening_hours=opening_hours or {},
                phone=phone,
                whatsapp_phone=whatsapp_phone,
            )
    except IntegrityError:
        raise ShopAlreadyExistsError() from None
    shop.trades.set(trades)
    publish_event("shop.created", {"shop_id": shop.pk})
    if owner.is_phone_verified:
        _change_status(shop, Shop.Status.PHONE_VERIFIED)
    return shop


@transaction.atomic
def update_shop(
    actor: User,
    shop: Shop,
    *,
    name: str = _UNSET,
    trades: Sequence[Trade] = _UNSET,
    quartier: Quartier | None = _UNSET,
    location: tuple[float, float] | None = _UNSET,
    opening_hours: dict[str, Any] = _UNSET,
    phone: str = _UNSET,
    whatsapp_phone: str = _UNSET,
) -> Shop:
    """Modifie les champs fournis (partiel). Une vitrine active reste complète."""
    locked = _lock(shop)
    _ensure_owner(actor, locked)
    if locked.status == Shop.Status.CLOSED:
        raise InvalidShopTransitionError("Une vitrine fermée n'est plus modifiable.")
    if locked.status == Shop.Status.ACTIVE:
        blanked = {
            "name": name is not _UNSET and not name.strip(),
            "trades": trades is not _UNSET and not trades,
            "quartier": quartier is not _UNSET and quartier is None,
        }
        missing = [field for field, is_blank in blanked.items() if is_blank]
        if missing:
            raise ShopIncompleteError(missing)
    fields = {
        "name": name,
        "quartier": quartier,
        "opening_hours": opening_hours,
        "phone": phone,
        "whatsapp_phone": whatsapp_phone,
    }
    for attr, value in fields.items():
        if value is not _UNSET:
            setattr(locked, attr, value)
    if location is not _UNSET:
        locked.location = _point(location)
    locked.save()
    if trades is not _UNSET:
        locked.trades.set(trades)
    return locked


@transaction.atomic
def activate_shop(actor: User, shop: Shop) -> Shop:
    locked = _lock(shop)
    _ensure_owner(actor, locked)
    _change_status(locked, Shop.Status.ACTIVE)
    return locked


def _transition_by_id(shop_id: int, target: str) -> Shop:
    with transaction.atomic():
        locked = Shop.objects.select_for_update().select_related("owner").get(pk=shop_id)
        _change_status(locked, target)
        return locked


def suspend_shop(shop_id: int) -> Shop:
    """Suspension par la modération (backoffice) : active -> suspendue."""
    return _transition_by_id(shop_id, Shop.Status.SUSPENDED)


def reinstate_shop(shop_id: int) -> Shop:
    """Levée de suspension : suspendue -> active (sous réserve d'une vitrine complète)."""
    return _transition_by_id(shop_id, Shop.Status.ACTIVE)


@transaction.atomic
def add_photo(actor: User, shop: Shop, storage_key: str) -> ShopPhoto:
    locked = _lock(shop)
    _ensure_owner(actor, locked)
    if locked.status == Shop.Status.CLOSED:
        raise InvalidShopTransitionError("Une vitrine fermée n'est plus modifiable.")
    count = locked.photos.count()
    if count >= MAX_PHOTOS:
        raise PhotoLimitError(details={"max": MAX_PHOTOS})
    photo, _ = ShopPhoto.objects.get_or_create(
        shop=locked, storage_key=storage_key, defaults={"position": count}
    )
    return photo


@transaction.atomic
def remove_photo(actor: User, shop: Shop, photo_id: int) -> bool:
    """Supprime la photo ; refuse de retirer la dernière d'une vitrine active."""
    locked = _lock(shop)
    _ensure_owner(actor, locked)
    photo = locked.photos.filter(pk=photo_id).first()
    if photo is None:
        return False
    if locked.status == Shop.Status.ACTIVE and locked.photos.count() == 1:
        raise ShopIncompleteError(["photo"])
    photo.delete()
    return True
