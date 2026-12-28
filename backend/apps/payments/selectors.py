"""Lectures des paiements."""

from __future__ import annotations

from datetime import datetime

from django.db.models import F, Q

from .models import Tariff


def tariff_in_force(
    product: str, *, duration_days: int, commune_id: int | None, at: datetime
) -> Tariff | None:
    """Tarif applicable à l'instant `at` : celui de la commune s'il existe, sinon le général ;
    dans les deux cas le dernier entré en effet."""
    return (
        Tariff.objects.filter(
            Q(commune__isnull=True) | Q(commune_id=commune_id),
            product=product,
            duration_days=duration_days,
            effective_from__lte=at,
        )
        .order_by(F("commune").asc(nulls_last=True), "-effective_from")
        .first()
    )
