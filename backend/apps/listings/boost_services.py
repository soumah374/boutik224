"""Boost d'annonce (BE-048) : seule écriture de `boosted_until` et `boost_commune`."""

from __future__ import annotations

from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from . import listing_selectors as selectors
from .models import Actor, Listing


@transaction.atomic
def start_boost(listing_id: int, *, commune_id: int, duration: timedelta) -> bool:
    """Service public (paiements) : met en avant une annonce publiée d'une vitrine active.
    Faux, sans rien écrire, si elle ne peut pas l'être maintenant."""
    listing = selectors.locked_listing(listing_id)
    if listing is None or not selectors.is_public(listing):
        return False
    listing.boosted_until = timezone.now() + duration
    listing.boost_commune_id = commune_id
    listing.save(update_fields=["boosted_until", "boost_commune", "updated_at"])
    listing.transition_to(Listing.Status.BOOSTED, Actor.SYSTEM)
    return True
