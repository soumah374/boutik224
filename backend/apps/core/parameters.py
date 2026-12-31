"""Durées métier réglables en base (BE-065).

Tant que rien n'est saisi, la valeur par défaut vaut (variable d'environnement pour trois d'entre
elles). Chaque saisie est une ligne datée de `DurationChange`, jamais modifiée : un droit suit la
valeur en vigueur quand il est né (`Schedule`), un changement ne vaut donc que pour la suite.

Lue en base à chaque usage, sans cache : la valeur est la même dans tous les processus. Sur une
liste ou un lot, charger le `Schedule` une fois. Écriture par le back-office seulement.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import reduce
from operator import or_

from django.conf import settings
from django.db import connection
from django.db.models import Q
from django.utils import timezone

from .exceptions import DomainError
from .models import DurationChange

LISTING_EXPIRY = "listing_expiry"
LISTING_ARCHIVE = "listing_archive"
REWARD_VALIDITY = "reward_validity"
CARD_INACTIVITY = "card_inactivity"
DISPUTE_WINDOW = "dispute_window"
REVIEW_WINDOW = "review_window"
BOOST_ACTIVATION = "boost_activation"

# Verrou consultatif des écritures de paramétrage (tarifs et durées) : une à la fois.
_LOCK_ID = 224_065


@dataclass(frozen=True)
class Definition:
    label: str
    default: Callable[[], int]
    minimum: int
    maximum: int


DEFINITIONS: dict[str, Definition] = {
    LISTING_EXPIRY: Definition(
        "Expiration d'une annonce sans mise à jour",
        lambda: int(settings.LISTING_EXPIRY_DAYS),
        7,
        730,
    ),
    LISTING_ARCHIVE: Definition(
        "Archivage d'une annonce expirée",
        lambda: int(settings.LISTING_ARCHIVE_AFTER_DAYS),
        7,
        730,
    ),
    REWARD_VALIDITY: Definition("Validité d'une récompense", lambda: 60, 7, 730),
    CARD_INACTIVITY: Definition("Inactivité d'une carte de fidélité", lambda: 365, 90, 1825),
    DISPUTE_WINDOW: Definition("Délai de contestation", lambda: 7, 1, 90),
    REVIEW_WINDOW: Definition("Délai pour donner un avis", lambda: 30, 1, 365),
    BOOST_ACTIVATION: Definition(
        "Attente d'un boost payé avant remboursement",
        lambda: int(settings.PAYMENT_BOOST_ACTIVATION_DAYS),
        1,
        365,
    ),
}


class InvalidDurationError(DomainError):
    code = "validation_error"
    message = "Données invalides."


@dataclass(frozen=True)
class Schedule:
    """Valeurs successives d'une durée. `changes` : (date de saisie, jours), dans l'ordre."""

    initial: int
    changes: tuple[tuple[datetime, int], ...] = ()

    def at(self, moment: datetime) -> timedelta:
        """Durée d'un droit né à `moment`."""
        days = self.initial
        for since, value in self.changes:
            if since > moment:
                break
            days = value
        return timedelta(days=days)

    def running(self, field: str, now: datetime) -> Q:
        """Lignes nées à `field` dont l'échéance n'est pas passée."""
        return self._matching(field, lambda delta: Q(**{f"{field}__gt": now - delta}))

    def elapsed(self, field: str, now: datetime) -> Q:
        """Lignes nées à `field` dont l'échéance est passée."""
        return self._matching(field, lambda delta: Q(**{f"{field}__lte": now - delta}))

    def _matching(self, field: str, due: Callable[[timedelta], Q]) -> Q:
        starts = [None, *(since for since, _ in self.changes)]
        ends = [*(since for since, _ in self.changes), None]
        values = [self.initial, *(value for _, value in self.changes)]
        periods = []
        for start, end, days in zip(starts, ends, values, strict=True):
            condition = due(timedelta(days=days))
            if start is not None:
                condition &= Q(**{f"{field}__gte": start})
            if end is not None:
                condition &= Q(**{f"{field}__lt": end})
            periods.append(condition)
        return reduce(or_, periods)


def schedules(*keys: str) -> list[Schedule]:
    """Les historiques de plusieurs durées, dans l'ordre demandé, en une seule requête."""
    rows: dict[str, list[tuple[datetime, int, int]]] = {key: [] for key in keys}
    found = (
        DurationChange.objects.filter(key__in=keys)
        .order_by("effective_from", "pk")
        .values_list("key", "effective_from", "days", "previous_days")
    )
    for key, since, days, previous in found:
        rows[key].append((since, days, previous))
    return [_schedule(key, rows[key]) for key in keys]


def _schedule(key: str, rows: list[tuple[datetime, int, int]]) -> Schedule:
    if not rows:
        return Schedule(DEFINITIONS[key].default())
    # La valeur d'avant le premier changement est figée par lui, quel que soit l'environnement.
    return Schedule(rows[0][2], tuple((since, days) for since, days, _ in rows))


def schedule(key: str) -> Schedule:
    return schedules(key)[0]


def current_days(key: str) -> int:
    return schedule(key).at(timezone.now()).days


def lock_writes() -> None:
    """Dans une transaction : les écritures de paramétrage passent une à une."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [_LOCK_ID])


def set_days(key: str, days: int) -> tuple[int, int] | None:
    """Nouvelle valeur à partir de maintenant ; renvoie (ancienne, nouvelle), ou None si c'est
    déjà la valeur saisie (demande rejouée). La première saisie est écrite même égale au défaut :
    elle le fige contre un changement d'environnement. À appeler dans une transaction."""
    definition = DEFINITIONS[key]
    if not definition.minimum <= days <= definition.maximum:
        raise InvalidDurationError(
            details={
                "value_days": [
                    f"Entre {definition.minimum} et {definition.maximum} jours.",
                ]
            }
        )
    lock_writes()
    now = timezone.now()
    last = DurationChange.objects.filter(key=key).order_by("effective_from", "pk").last()
    old = definition.default() if last is None else last.days
    if last is not None and old == days:
        return None
    if last is not None:  # horloges de serveurs décalées : l'ordre des saisies fait foi
        now = max(now, last.effective_from + timedelta(microseconds=1))
    DurationChange.objects.create(key=key, days=days, previous_days=old, effective_from=now)
    return old, days
