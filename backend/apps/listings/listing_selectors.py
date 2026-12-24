"""Lectures des annonces (BE-024). Une annonce supprimée n'est jamais renvoyée."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from django.db.models import QuerySet

from .models import Listing, ListingPhoto


def listings() -> QuerySet[Listing]:
    """Annonces avec leurs relations d'affichage (pas de N+1)."""
    return (
        Listing.objects.filter(deleted_at__isnull=True)
        .select_related("shop", "category")
        .prefetch_related("photos")
    )


def get_listing(listing_id: int) -> Listing | None:
    return listings().filter(pk=listing_id).first()


def locked_listing(listing_id: int) -> Listing | None:
    """À appeler dans une transaction : verrouille la seule ligne de l'annonce (`of=self`)."""
    return (
        Listing.objects.select_for_update(of=("self",))
        .select_related("shop")
        .filter(pk=listing_id, deleted_at__isnull=True)
        .first()
    )


def is_public(listing: Listing) -> bool:
    return False


def media_ids_in_use(media_ids: Sequence[uuid.UUID]) -> set[uuid.UUID]:
    """Médias référencés par au moins une annonce (pour le nettoyage, BE-021-d)."""
    used = ListingPhoto.objects.filter(media_id__in=media_ids)
    return set(used.values_list("media_id", flat=True))
