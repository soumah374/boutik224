"""Boost d'annonce (BE-048) : seule écriture de `boosted_until` et `boost_commune`.

Un boost est « en cours » tant que sa date de fin n'est pas passée, même si l'annonce n'est plus
boostée (vendue : il reprend si elle est remise en vente avant cette date).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from time import monotonic

from django.conf import settings
from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone

from apps.shops import services as shop_services

from . import listing_selectors as selectors
from .models import Actor, Listing

logger = logging.getLogger(__name__)

SWEEP_MAX_SECONDS = 45  # sous la période de beat


class BoostResult(StrEnum):
    STARTED = "started"
    UNAVAILABLE = "unavailable"  # non boostable pour le moment
    OTHER_ZONE = "other_zone"  # boost d'une autre commune en cours
    TOO_LATE = "too_late"
    GONE = "gone"  # ne reviendra jamais


@dataclass(frozen=True)
class BoostAttempt:
    result: BoostResult
    ends_at: datetime | None = None  # fin du boost démarré, ou de celui qui bloque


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
def start_boost(
    listing_id: int, *, commune_id: int, duration: timedelta, not_after: datetime
) -> BoostAttempt:
    """Service public (paiements) : met en avant une annonce publiée d'une vitrine active, ou
    prolonge son boost de la même commune. Ne démarre plus à partir de `not_after`, sauf après
    l'attente d'un boost d'une autre commune. Sans écriture si le résultat n'est pas `STARTED`."""
    listing = selectors.locked_listing(listing_id)
    if listing is None or _never_returns(listing):
        return BoostAttempt(BoostResult.GONE)
    running = in_progress(listing)
    if running is not None and running.commune_id != commune_id:
        return BoostAttempt(BoostResult.OTHER_ZONE, running.ends_at)
    if timezone.now() >= not_after:
        return BoostAttempt(BoostResult.TOO_LATE)
    if not selectors.is_public(listing):
        return BoostAttempt(BoostResult.UNAVAILABLE)
    begin = timezone.now() if running is None else running.ends_at
    listing.boosted_until = begin + duration
    listing.boost_commune_id = commune_id
    listing.save(update_fields=["boosted_until", "boost_commune", "updated_at"])
    if listing.status == Listing.Status.PUBLISHED:
        listing.transition_to(Listing.Status.BOOSTED, Actor.SYSTEM)
    return BoostAttempt(BoostResult.STARTED, listing.boosted_until)


def _never_returns(listing: Listing) -> bool:
    """Archivée (état final, suppression comprise) ou vitrine fermée."""
    return (
        listing.status == Listing.Status.ARCHIVED
        or listing.shop.status == shop_services.STATE_CLOSED
    )


# ------------------------------------------------------------------------ balayage (beat)
def _sweep(due: QuerySet[Listing], move: Callable[[Listing], None], deadline: float) -> None:
    """Lot après lot, une transaction chacun, lignes prises par `SKIP LOCKED` : ni attente, ni
    écrasement. L'échec d'une annonce n'arrête pas les autres. Rejouable."""
    size = int(settings.LISTING_LIFECYCLE_BATCH_SIZE)
    skip: list[int] = []
    more = True
    while more and monotonic() < deadline:
        with transaction.atomic():
            batch = selectors.lock_free_rows(due.exclude(pk__in=skip), size)
            for listing in batch:
                try:
                    with transaction.atomic():
                        move(listing)
                except Exception as error:
                    # Identifiant et type seuls : le message d'erreur peut contenir des données.
                    logger.error(
                        "listing_boost_failed listing=%s error=%s",
                        listing.pk,
                        type(error).__name__,
                    )
                    skip.append(listing.pk)
        more = len(batch) == size


def _end(listing: Listing) -> None:
    listing.transition_to(Listing.Status.PUBLISHED, Actor.SYSTEM)


def sync_boosts() -> None:
    """Termine les boosts arrivés à leur date de fin."""
    deadline = monotonic() + SWEEP_MAX_SECONDS
    _sweep(selectors.boosts_to_end(timezone.now()), _end, deadline)
