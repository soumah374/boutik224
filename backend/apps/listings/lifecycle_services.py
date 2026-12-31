"""Expiration et archivage automatiques (BE-025, États 4.7).

Une transaction par vitrine et par lot : les changements d'état et l'événement qui prévient le
propriétaire sont écrits ensemble, un seul par lot. Rejouable : ce qui a changé d'état n'est plus
à traiter. L'état de départ fait foi, rien n'est mémorisé entre deux exécutions.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from time import monotonic

from django.conf import settings
from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone

from apps.core.outbox import publish_event

from . import boost_services
from . import listing_selectors as selectors
from .lifecycle_rules import LifecycleRules, lifecycle_rules
from .models import Actor, Listing

logger = logging.getLogger(__name__)

EVENT_EXPIRED = "listing.expired"
EVENT_ARCHIVED = "listing.archived"
EVENT_VERSION = 1


def lifecycle_dates(
    listing: Listing, rules: LifecycleRules | None = None
) -> tuple[datetime | None, datetime | None]:
    """(expiration, archivage) prévus : à partir de ces dates, à la prochaine exécution de la
    tâche. Rien pour un état sans échéance ou une vitrine masquée (délai gelé).
    `listing.shop` doit être chargée ; `rules` : chargées une fois par l'appelant d'une liste."""
    if not listing.shop.is_public:
        return None, None
    rules = rules or lifecycle_rules()
    if listing.status in selectors.PUBLIC_STATES:
        expiry = listing.refreshed_at + rules.expire_after.at(listing.refreshed_at)
        boost_end = boost_services.end_of(listing)  # pas d'expiration avant la fin d'un boost
        return expiry if boost_end is None else max(expiry, boost_end), None
    if listing.status == Listing.Status.EXPIRED:
        since = listing.status_changed_at
        return None, since + rules.archive_after.at(since)
    return None, None


@dataclass
class LifecycleReport:
    expired: int = 0
    archived: int = 0
    failed: int = 0  # annonces, ou vitrines entières, à reprendre à la prochaine exécution
    interrupted: bool = False  # budget de temps épuisé : il reste peut-être à faire


@dataclass(frozen=True)
class _Batch:
    found: int
    moved: list[int]
    failed: list[int]


@transaction.atomic
def _move_batch(
    due: QuerySet[Listing], shop_id: int, skip: Sequence[int], target: str, event: str
) -> _Batch:
    """Un lot d'une vitrine. L'échec d'une annonce n'annule que son point de sauvegarde."""
    size = int(settings.LISTING_LIFECYCLE_BATCH_SIZE)
    found = selectors.lock_free_rows(due.filter(shop_id=shop_id).exclude(pk__in=skip), size)
    moved: list[int] = []
    failed: list[int] = []
    for listing in found:
        try:
            with transaction.atomic():
                listing.transition_to(target, Actor.SYSTEM)
        except Exception as error:
            # Identifiant et type seuls : le message d'erreur peut contenir des données.
            logger.error(
                "listing_lifecycle_failed listing=%s error=%s", listing.pk, type(error).__name__
            )
            failed.append(listing.pk)
        else:
            moved.append(listing.pk)
    if moved:
        publish_event(event, {"version": EVENT_VERSION, "shop_id": shop_id, "listing_ids": moved})
    return _Batch(len(found), moved, failed)


def _move_due(
    due: QuerySet[Listing], target: str, event: str, deadline: float, report: LifecycleReport
) -> int:
    """Toutes les vitrines concernées, lot après lot. Renvoie le nombre d'annonces déplacées."""
    total = 0
    for shop_id in list(due.values_list("shop_id", flat=True).distinct().order_by("shop_id")):
        skip: list[int] = []
        more = True
        while more:
            if monotonic() >= deadline:
                report.interrupted = True
                return total
            try:
                batch = _move_batch(due, shop_id, skip, target, event)
            except Exception as error:
                logger.error(
                    "listing_lifecycle_failed shop=%s error=%s", shop_id, type(error).__name__
                )
                report.failed += 1
                break
            total += len(batch.moved)
            report.failed += len(batch.failed)
            skip += batch.failed
            more = batch.found == int(settings.LISTING_LIFECYCLE_BATCH_SIZE)
    return total


def apply_lifecycle() -> LifecycleReport:
    """Expire les annonces sans mise à jour, puis archive les expirées."""
    rules = lifecycle_rules()
    now = timezone.now()
    deadline = monotonic() + int(settings.LISTING_LIFECYCLE_MAX_SECONDS)
    report = LifecycleReport()
    report.expired = _move_due(
        selectors.due_to_expire(rules.expire_after.elapsed("refreshed_at", now)),
        Listing.Status.EXPIRED,
        EVENT_EXPIRED,
        deadline,
        report,
    )
    report.archived = _move_due(
        selectors.due_to_archive(rules.archive_after.elapsed("status_changed_at", now)),
        Listing.Status.ARCHIVED,
        EVENT_ARCHIVED,
        deadline,
        report,
    )
    return report
