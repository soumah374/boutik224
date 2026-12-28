"""Logique métier des paiements. Les vues et les adaptateurs n'écrivent que par ce module."""

from __future__ import annotations

import logging
import uuid
from datetime import timedelta

import redis
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.core.exceptions import RateLimitedError
from apps.core.rate_limit import hit
from apps.listings import listing_services
from apps.referentials import selectors as referential_selectors

from . import selectors
from .errors import (
    IdempotencyConflictError,
    InvalidOrderError,
    OrderAccountDeletedError,
    PriceUnavailableError,
)
from .models import PaymentOrder, Product

logger = logging.getLogger(__name__)


def _enforce_quota(user_id: int) -> None:
    try:
        result = hit(
            f"payments:order:quota:user:{user_id}",
            limit=int(settings.PAYMENT_ORDER_LIMIT),
            window_seconds=int(settings.PAYMENT_ORDER_WINDOW_SECONDS),
        )
    except redis.RedisError:  # aucune somme n'est engagée à la création
        logger.error("payment_order_quota_unavailable")
        return
    if not result.allowed:
        raise RateLimitedError(retry_after=result.retry_after)


@transaction.atomic
def create_order(
    buyer: User,
    *,
    idempotency_key: uuid.UUID,
    product: str,
    listing_id: int,
    duration_days: int,
    commune: str,
    operator: str,
) -> tuple[PaymentOrder, bool]:
    """Commande au tarif en vigueur. Renvoie (commande, créée) : la même clé avec la même demande
    renvoie la commande existante, quelles que soient les conditions depuis."""
    # Verrou du compte : une demande à la fois par acheteur, et jamais après sa suppression.
    live = User.objects.select_for_update().filter(pk=buyer.pk, anonymized_at__isnull=True)
    if live.first() is None:
        raise OrderAccountDeletedError()
    existing = selectors.order_by_key(buyer.pk, idempotency_key)
    if existing is not None:
        asked = (product, listing_id, duration_days, commune, operator)
        stored = (
            existing.product,
            existing.target_id,
            existing.duration_days,
            existing.commune.code if existing.commune else None,
            existing.operator,
        )
        if asked != stored:
            raise IdempotencyConflictError()
        return existing, False
    if product != Product.LISTING_BOOST:
        raise InvalidOrderError(details={"product": ["Ce produit n'est pas encore en vente."]})
    zone = referential_selectors.active_commune(commune)
    if zone is None:
        raise InvalidOrderError(details={"commune": ["Commune inconnue."]})
    _enforce_quota(buyer.pk)
    listing_services.check_boostable(buyer.pk, listing_id)
    now = timezone.now()
    tariff = selectors.tariff_in_force(
        product, duration_days=duration_days, commune_id=zone.pk, at=now
    )
    if tariff is None:
        raise PriceUnavailableError()
    order = PaymentOrder.objects.create(
        buyer=buyer,
        product=product,
        target_id=listing_id,
        commune=zone,
        amount=tariff.amount,
        duration_days=duration_days,
        operator=operator,
        idempotency_key=idempotency_key,
        created_at=now,
        status_changed_at=now,
        expires_at=now + timedelta(seconds=int(settings.PAYMENT_ORDER_TTL_SECONDS)),
    )
    return order, True
