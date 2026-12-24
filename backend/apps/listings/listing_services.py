"""Logique métier des annonces (BE-024). Les vues n'écrivent que par ce module."""

from __future__ import annotations

import re
import uuid
from collections.abc import Sequence
from typing import Any

from django.db import transaction

from apps.accounts.models import User
from apps.core.log_filters import mask_phone_numbers
from apps.core.public_text import clean_public_text
from apps.shops import services as shop_services

from . import listing_selectors as selectors
from . import services as media_services
from .errors import (
    InvalidListingError,
    ListingAccountDeletedError,
    ListingHiddenError,
    ListingMediaFailedError,
    ListingMediaNotReadyError,
    ListingMediaUnknownError,
    ListingNotModifiableError,
    ListingNotProfessionalError,
    ListingPhotoLimitError,
    NotListingOwnerError,
    ShopClosedError,
    ShopRequiredError,
)
from .models import (
    DESCRIPTION_MAX_LENGTH,
    MAX_LISTING_PHOTOS,
    TITLE_MAX_LENGTH,
    Listing,
    ListingPhoto,
)

_BLANK_LINES = re.compile(r"\n{3,}")
EDITABLE_FIELDS = ("title", "description", "price", "category", "stock")
# États visibles (ou rétablissables sans repasser par le traitement) : photos prêtes exigées.
READY_PHOTOS_ONLY = frozenset(
    {Listing.Status.PUBLISHED, Listing.Status.BOOSTED, Listing.Status.SUSPENDED}
)


def _clean_title(title: str) -> str:
    cleaned = mask_phone_numbers(clean_public_text(title))[:TITLE_MAX_LENGTH].strip()
    if not cleaned:
        raise InvalidListingError(details={"title": ["Ce champ ne peut être vide."]})
    return cleaned


def _clean_description(description: str) -> str:
    """Texte brut sur plusieurs lignes : nettoyé ligne par ligne, numéros masqués."""
    lines = "\n".join(clean_public_text(line) for line in description.splitlines())
    text = _BLANK_LINES.sub("\n\n", lines).strip()
    return mask_phone_numbers(text)[:DESCRIPTION_MAX_LENGTH].strip()


def _clean_texts(fields: dict[str, Any]) -> None:
    if "title" in fields:
        fields["title"] = _clean_title(fields["title"])
    if "description" in fields:
        fields["description"] = _clean_description(fields["description"])


def _check_coherence(listing: Listing) -> None:
    """Règles qui lient les champs selon le type (produit ou service)."""
    errors: dict[str, list[str]] = {}
    if listing.kind == Listing.Kind.PRODUCT:
        if listing.price is None:
            errors["price"] = ["Obligatoire pour un produit."]
        if listing.category_id is None:
            errors["category"] = ["Obligatoire pour un produit."]
    elif listing.stock is not None:
        errors["stock"] = ["Un service n'a pas de stock."]
    if errors:
        raise InvalidListingError(details=errors)


def _require_professional(actor: User) -> None:
    if actor.role != User.Role.PRO:
        raise ListingNotProfessionalError()


def _lock_live_account(user: User) -> None:
    """Comme pour la vitrine : attend une suppression de compte en cours, qui ne pourrait pas
    effacer une annonce insérée après son passage."""
    live = User.objects.select_for_update().filter(pk=user.pk, anonymized_at__isnull=True)
    if live.first() is None:
        raise ListingAccountDeletedError()


def ensure_can_manage(actor: User, listing: Listing) -> None:
    """Propriétaire seul. Un tiers n'apprend rien d'une annonce qui n'est pas publique."""
    if listing.shop.owner_id != actor.pk:
        if not selectors.is_public(listing):
            raise ListingHiddenError()
        raise NotListingOwnerError()


def _lock(listing_id: int) -> Listing:
    """Verrou de la ligne annonce seule ; une annonce supprimée entre-temps n'existe plus."""
    listing = selectors.locked_listing(listing_id)
    if listing is None:
        raise ListingHiddenError()
    return listing


def _lock_own(actor: User, listing_id: int) -> Listing:
    listing = _lock(listing_id)
    ensure_can_manage(actor, listing)
    return listing


def _set_photos(listing: Listing, owner: User, media_ids: Sequence[uuid.UUID]) -> None:
    """Remplace les photos par `media_ids`, dans cet ordre (tout ou rien).

    À appeler avec la ligne de l'annonce verrouillée (ou juste créée).
    """
    if len(media_ids) > MAX_LISTING_PHOTOS:
        raise ListingPhotoLimitError(details={"max": MAX_LISTING_PHOTOS})
    if len(set(media_ids)) != len(media_ids):
        raise InvalidListingError(details={"photos": ["Chaque photo une seule fois."]})
    states = media_services.media_states(media_ids, owner_id=owner.pk, lock=True)
    for media_id in media_ids:
        state = states.get(media_id)
        if state is None:
            raise ListingMediaUnknownError()
        if state == media_services.STATE_FAILED:
            raise ListingMediaFailedError()
        too_early = state == media_services.STATE_PENDING or (
            listing.status in READY_PHOTOS_ONLY and state != media_services.STATE_READY
        )
        if too_early:
            raise ListingMediaNotReadyError(details={"status": state})
    listing.photos.all().delete()
    ListingPhoto.objects.bulk_create(
        ListingPhoto(listing=listing, media_id=media_id, position=position)
        for position, media_id in enumerate(media_ids)
    )


@transaction.atomic
def create_listing(
    owner: User,
    *,
    kind: str,
    title: str,
    photos: Sequence[uuid.UUID] = (),
    **fields: Any,
) -> Listing:
    """Crée un brouillon dans la vitrine du professionnel."""
    _require_professional(owner)
    _lock_live_account(owner)
    shop = shop_services.owner_shop(owner.pk)
    if shop is None:
        raise ShopRequiredError()
    if shop.status == shop_services.STATE_CLOSED:
        raise ShopClosedError()
    fields["title"] = title
    _clean_texts(fields)
    listing = Listing(shop_id=shop.id, kind=kind, **fields)
    _check_coherence(listing)
    listing.save()
    _set_photos(listing, owner, photos)
    return listing


@transaction.atomic
def update_listing(actor: User, listing_id: int, **changes: Any) -> Listing:
    """Modification partielle des champs fournis."""
    listing = _lock_own(actor, listing_id)
    _require_professional(actor)
    if listing.status == Listing.Status.ARCHIVED:
        raise ListingNotModifiableError()
    _clean_texts(changes)
    for name in EDITABLE_FIELDS:
        if name in changes:
            setattr(listing, name, changes[name])
    _check_coherence(listing)
    listing.save(update_fields=[*[n for n in EDITABLE_FIELDS if n in changes], "updated_at"])
    if "photos" in changes:
        _set_photos(listing, actor, changes["photos"])
    return listing
