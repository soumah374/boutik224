"""Photos de présentation de la vitrine (BE-077) : la première est la couverture.

Une photo désigne un média envoyé et traité (BE-021), comme une réalisation ; elle s'en distingue
par sa limite (10) et parce qu'une vitrine n'est activée qu'avec elle.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from django.db import transaction
from django.db.models import F

from apps.accounts import professional
from apps.accounts.errors import AccountDisabledError
from apps.accounts.models import User
from apps.listings import services as media_services

from .errors import AccountDeletedError, NotProfessionalError, PhotoLimitError, ShopIncompleteError
from .models import Shop, ShopPhoto
from .services import apply_order, ensure_media_attachable, ensure_open, lock_for_media_write

MAX_PHOTOS = 10


def _lock_account(actor: User) -> User:
    """Compte relu sous verrou (ordre général : compte puis vitrine) : ni la session ni le jeton
    ne disent son rôle du moment."""
    account, _ = professional.lock_shop_creator(actor.pk)
    if account.is_anonymized:
        raise AccountDeletedError()
    if not account.is_active:
        raise AccountDisabledError()
    return account


@transaction.atomic
def add_photo(actor: User, shop: Shop, media_id: uuid.UUID) -> tuple[ShopPhoto, bool]:
    """Ajoute un média prêt après les autres photos ; renvoie `(photo, créée)`.

    Rejouer la même demande (réseau instable) renvoie la photo existante. Réservé aux
    professionnels : un compte remis en client garde ses photos mais n'en ajoute plus.
    """
    account = _lock_account(actor)
    locked = lock_for_media_write(account, shop)
    if account.role != User.Role.PRO:
        raise NotProfessionalError()
    ensure_open(locked)
    ensure_media_attachable(account, media_id)
    photos = list(locked.photos.all())
    existing = next((photo for photo in photos if photo.media_id == media_id), None)
    if existing is not None:
        return existing, False
    if len(locked.usable_photos()) >= MAX_PHOTOS:
        raise PhotoLimitError(details={"max": MAX_PHOTOS})
    photo = ShopPhoto.objects.create(
        shop=locked,
        media_id=media_id,
        storage_key=str(media_id),
        position=max((item.position for item in photos), default=-1) + 1,
    )
    media_services.mark_used([media_id])
    return photo, True


@transaction.atomic
def remove_photo(actor: User, shop: Shop, photo_id: int) -> bool:
    """Retire la photo ; une vitrine active garde au moins une photo disponible.

    Le média reste réutilisable ; inutilisé, il est supprimé après 7 jours (BE-021-d). Permis
    aussi sur une vitrine fermée et à un compte remis en client.
    """
    locked = lock_for_media_write(actor, shop)
    photo = locked.photos.filter(pk=photo_id).first()
    if photo is None:
        return False
    last_usable = [item.pk for item in locked.usable_photos()] == [photo.pk]
    if locked.status == Shop.Status.ACTIVE and last_usable:
        raise ShopIncompleteError(["photo"])
    removed_at = photo.position
    photo.delete()
    locked.photos.filter(position__gt=removed_at).update(position=F("position") - 1)
    return True


@transaction.atomic
def reorder_photos(actor: User, shop: Shop, ids: Sequence[int]) -> list[ShopPhoto]:
    """Applique l'ordre de `ids`, liste complète des photos publiées : la première est la
    couverture."""
    locked = lock_for_media_write(actor, shop)
    ensure_open(locked)
    return apply_order(
        list(locked.photos.all()),
        locked.usable_photos(),
        ids,
        "La liste doit contenir chaque photo de la vitrine, une seule fois.",
    )
