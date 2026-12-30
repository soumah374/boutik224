"""Lectures des paiements."""

from __future__ import annotations

import uuid
from datetime import datetime

from django.db.models import F, Q, QuerySet

from .models import PaymentOrder, Tariff


def orders_of(buyer_id: int) -> QuerySet[PaymentOrder]:
    return PaymentOrder.objects.filter(buyer_id=buyer_id).select_related("commune")


def order_of(buyer_id: int, order_id: int) -> PaymentOrder | None:
    return orders_of(buyer_id).filter(pk=order_id).first()


def order_by_key(buyer_id: int, idempotency_key: uuid.UUID) -> PaymentOrder | None:
    return orders_of(buyer_id).filter(idempotency_key=idempotency_key).first()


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


def order_by_id(order_id: int, *, operator: str | None = None) -> PaymentOrder | None:
    """Pour les services des opérateurs : sans filtre d'acheteur, jamais pour l'API."""
    orders = PaymentOrder.objects.filter(pk=order_id)
    return (orders.filter(operator=operator) if operator else orders).first()


def order_by_initiation(operator: str, fingerprint: str) -> PaymentOrder | None:
    if not fingerprint:
        return None
    return PaymentOrder.objects.filter(
        operator=operator, initiation_fingerprint=fingerprint
    ).first()
