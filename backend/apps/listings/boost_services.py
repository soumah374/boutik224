"""Boost d'annonce (BE-048) : seule écriture de `boosted_until` et `boost_commune`.

Un boost est « en cours » tant qu'il lui reste du temps, même si l'annonce n'est plus boostée
(vendue : il reprend si elle est remise en vente avant la date de fin).

Le compteur s'arrête (`boost_paused_at`) tant que l'annonce est suspendue ou sa vitrine masquée :
`boosted_until - boost_paused_at` est le temps à rendre. Vente : perdu sauf remise en vente.
Archivage et suppression : perdu.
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
    commune_name: str
    ends_at: datetime
    paused: bool


def end_of(listing: Listing) -> datetime | None:
    """Fin du boost en cours (reportée d'autant tant que le compteur est arrêté), sinon nulle."""
    end = listing.boosted_until
    if end is None:
        return None
    now = timezone.now()
    if listing.boost_paused_at is not None:
        end = now + (end - listing.boost_paused_at)
    return end if end > now else None


def in_progress(listing: Listing) -> CurrentBoost | None:
    """Boost en cours d'une annonce (`listing.boost_commune` chargée de préférence)."""
    end = end_of(listing)
    commune = listing.boost_commune  # présente avec la date (listing_boost_date_and_zone)
    if end is None or commune is None:
        return None
    paused = listing.boost_paused_at is not None
    return CurrentBoost(commune.pk, commune.code, commune.name, end, paused)


def count_in_commune(commune_id: int) -> int:
    """Service public (paiements) : boosts de la commune à qui il reste du temps."""
    return selectors.boosts_in_commune(commune_id).count()


def current_boost(listing_id: int) -> CurrentBoost | None:
    """Service public (paiements)."""
    listing = selectors.get_listing(listing_id)
    if listing is None or _never_returns(listing):
        return None
    return in_progress(listing)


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
    other_zone = running is not None and running.commune_id != commune_id
    # Arrêté, l'autre boost ne finira pas tout seul : c'est l'annonce qui est attendue.
    if running is not None and other_zone and not running.paused:
        return BoostAttempt(BoostResult.OTHER_ZONE, running.ends_at)
    if timezone.now() >= not_after:
        return BoostAttempt(BoostResult.TOO_LATE)
    if other_zone or not selectors.is_public(listing):
        return BoostAttempt(BoostResult.UNAVAILABLE)
    unpause(listing)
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


# ------------------------------------------------ à appeler avec la ligne annonce verrouillée
def pause(listing: Listing) -> None:
    """Arrête le compteur d'un boost en cours."""
    if listing.boost_paused_at is None and end_of(listing) is not None:
        listing.boost_paused_at = timezone.now()
        listing.save(update_fields=["boost_paused_at", "updated_at"])


def unpause(listing: Listing) -> None:
    """Relance le compteur : la date de fin recule de la durée de l'arrêt."""
    if listing.boost_paused_at is None or listing.boosted_until is None:
        return
    listing.boosted_until += timezone.now() - listing.boost_paused_at
    listing.boost_paused_at = None
    listing.save(update_fields=["boosted_until", "boost_paused_at", "updated_at"])


def restore(listing: Listing) -> None:
    """Annonce de nouveau publiée et visible : le temps restant lui est rendu."""
    if not selectors.is_public(listing) or end_of(listing) is None:
        return
    unpause(listing)
    if listing.status == Listing.Status.PUBLISHED:
        listing.transition_to(Listing.Status.BOOSTED, Actor.SYSTEM)


def forfeit(listing: Listing) -> None:
    """Boost perdu (archivage)."""
    listing.boosted_until = listing.boost_commune = listing.boost_paused_at = None
    listing.save(update_fields=["boosted_until", "boost_commune", "boost_paused_at", "updated_at"])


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
    """Arrête le compteur des vitrines masquées, le relance à leur retour, termine les boosts
    arrivés à leur date de fin. La suspension d'une annonce, elle, est prise en compte à
    l'instant (`listing_services`)."""
    deadline = monotonic() + SWEEP_MAX_SECONDS
    now = timezone.now()
    _sweep(selectors.boosts_to_pause(now), pause, deadline)
    _sweep(selectors.boosts_to_restore(now), restore, deadline)
    _sweep(selectors.boosts_to_end(now), _end, deadline)
