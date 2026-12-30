"""Boost d'annonce (BE-048) : seule écriture de `boosted_until` et `boost_commune`.

Un boost est « en cours » tant que sa date de fin n'est pas passée, même si l'annonce n'est plus
boostée (vendue : il reprend si elle est remise en vente avant cette date).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from django.db import transaction
from django.utils import timezone

from . import listing_selectors as selectors
from .models import Actor, Listing


@dataclass(frozen=True)
class CurrentBoost:
    commune_id: int
    commune_code: str
    ends_at: datetime


def in_progress(listing: Listing) -> CurrentBoost | None:
    """Boost en cours d'une annonce (`listing.boost_commune` chargée de préférence)."""
    if listing.boosted_until is None or listing.boosted_until <= timezone.now():
        return None
    commune = listing.boost_commune
    assert commune is not None  # noqa: S101 - contrainte listing_boost_date_and_zone
    return CurrentBoost(commune.pk, commune.code, listing.boosted_until)


def current_boost(listing_id: int) -> CurrentBoost | None:
    """Service public (paiements)."""
    listing = selectors.get_listing(listing_id)
    return None if listing is None else in_progress(listing)


@transaction.atomic
def start_boost(listing_id: int, *, commune_id: int, duration: timedelta) -> bool:
    """Service public (paiements) : met en avant une annonce publiée d'une vitrine active, ou
    prolonge son boost de la même commune. Faux, sans rien écrire, si c'est impossible maintenant
    (annonce non boostable, ou boost d'une autre commune en cours)."""
    listing = selectors.locked_listing(listing_id)
    if listing is None:
        return False
    running = in_progress(listing)
    if running is not None and running.commune_id != commune_id:
        return False
    if not selectors.is_public(listing):
        return False
    start = timezone.now() if running is None else running.ends_at
    listing.boosted_until = start + duration
    listing.boost_commune_id = commune_id
    listing.save(update_fields=["boosted_until", "boost_commune", "updated_at"])
    if listing.status == Listing.Status.PUBLISHED:
        listing.transition_to(Listing.Status.BOOSTED, Actor.SYSTEM)
    return True
