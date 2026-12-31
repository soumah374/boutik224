"""Saisie et retrait des tarifs (BE-065). Appelé par le back-office, qui contrôle les droits et
trace la décision. Aucune ligne n'est modifiée ni supprimée ; les commandes gardent leur montant.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from django.db import transaction
from django.utils import timezone

from apps.core import parameters

from . import selectors
from .errors import (
    InvalidTariffError,
    TariffConflictError,
    TariffNotFoundError,
    TariffNotWithdrawableError,
)
from .models import Tariff, TariffWithdrawal


@dataclass(frozen=True)
class TariffWrite:
    tariff: Tariff
    created: bool  # faux : demande rejouée, rien n'a été écrit
    previous_amount: int | None = None  # prix de la même offre juste avant


@transaction.atomic
def create_tariff(
    *,
    product: str,
    duration_days: int,
    commune_id: int | None,
    amount: int,
    effective_from: datetime | None = None,
) -> TariffWrite:
    """Nouveau prix d'une offre (durée, commune ou toutes), tout de suite ou à une date future.

    Rejouable : le même prix déjà en vigueur, ou déjà prévu au même instant, n'est pas réécrit."""
    parameters.lock_writes()  # une saisie à la fois
    offer = {"product": product, "duration_days": duration_days, "commune_id": commune_id}
    now = timezone.now()
    if effective_from is None:
        current = selectors.offer_tariff(**offer, at=now)
        if current is not None and current.amount == amount:
            return TariffWrite(current, created=False)
    else:
        same = Tariff.objects.filter(**offer, effective_from=effective_from).first()
        if same is not None:
            if same.amount != amount or hasattr(same, "withdrawal"):
                raise TariffConflictError()
            return TariffWrite(same, created=False)
        if effective_from < now:
            raise InvalidTariffError(
                details={"effective_from": ["La date d'effet ne peut pas être passée."]}
            )
    start = effective_from or now
    before = selectors.offer_tariff(**offer, at=start)
    tariff = Tariff.objects.create(**offer, amount=amount, effective_from=start)
    return TariffWrite(tariff, True, None if before is None else before.amount)


@transaction.atomic
def withdraw_tariff(tariff_id: int) -> TariffWrite:
    """Annule un tarif à venir, ou arrête l'offre du tarif en vigueur (aucun tarif précédent ne
    revient ; une commune retombe sur le tarif général). Rejouable."""
    parameters.lock_writes()
    tariff = Tariff.objects.filter(pk=tariff_id).first()
    if tariff is None:
        raise TariffNotFoundError()
    if hasattr(tariff, "withdrawal"):
        return TariffWrite(tariff, created=False)
    now = timezone.now()
    if tariff.effective_from <= now:
        current = selectors.offer_tariff(
            product=tariff.product,
            duration_days=tariff.duration_days,
            commune_id=tariff.commune_id,
            at=now,
        )
        if current is None or current.pk != tariff.pk:
            raise TariffNotWithdrawableError()
    TariffWithdrawal.objects.create(tariff=tariff, withdrawn_at=now)
    return TariffWrite(tariff, created=True, previous_amount=tariff.amount)
