"""Logique métier des paiements. Les vues et les adaptateurs n'écrivent que par ce module."""

from __future__ import annotations

import logging
import re
import uuid
from datetime import timedelta

import redis
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.core.exceptions import RateLimitedError
from apps.core.outbox import publish_event
from apps.core.rate_limit import hit
from apps.listings import listing_services
from apps.referentials import selectors as referential_selectors

from . import selectors
from .errors import (
    IdempotencyConflictError,
    InvalidOrderError,
    OrderAccountDeletedError,
    OrderExpiredError,
    OrderNotFoundError,
    PaymentAmountMismatchError,
    PaymentReferenceConflictError,
    PriceUnavailableError,
)
from .models import PaymentAnomaly, PaymentOrder, Product

logger = logging.getLogger(__name__)

EVENT_ORDER_PAID = "payment.order_paid"
EVENT_VERSION = 1
EXPIRY_BATCH_SIZE = 500
_PROVIDER_REFERENCE = re.compile(r"[A-Za-z0-9._:-]{1,100}")
_Status = PaymentOrder.Status
_PAID_STATES = frozenset(
    {_Status.PAID, _Status.SERVICE_ACTIVATED, _Status.COMPLETED, _Status.REFUNDED}
)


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


# ------------------------------------------------------------- expiration (15 minutes)
def expire_due_orders(
    *, buyer_id: int | None = None, order_id: int | None = None, batch_size: int = EXPIRY_BATCH_SIZE
) -> int:
    """Expire les commandes dont le délai est dépassé, par lots. Une commande tenue par une autre
    écriture est sautée : la tâche n'attend ni n'écrase personne. Rejouable."""
    due = PaymentOrder.objects.filter(
        status__in=PaymentOrder.OPEN_STATES, expires_at__lte=timezone.now()
    )
    if buyer_id is not None:
        due = due.filter(buyer_id=buyer_id)
    if order_id is not None:
        due = due.filter(pk=order_id)
    total = 0
    while True:
        with transaction.atomic():
            batch = list(due.select_for_update(skip_locked=True).order_by("pk")[:batch_size])
            for order in batch:
                order.transition_to(_Status.EXPIRED)
        total += len(batch)
        if len(batch) < batch_size:
            return total


# ------------------------------------------------------- service des adaptateurs (BE-046/047)
# Appelés hors de toute transaction (`durable`) : une expiration ou une anomalie constatée reste
# enregistrée même quand l'appel est ensuite refusé.
def _lock(order_id: int) -> PaymentOrder:
    order = PaymentOrder.objects.select_for_update().filter(pk=order_id).first()
    if order is None:
        raise OrderNotFoundError()
    return order


def _check_reference(reference: str) -> None:
    if not _PROVIDER_REFERENCE.fullmatch(reference):
        raise ValueError("Référence opérateur inutilisable.")


def _reference_taken(order: PaymentOrder, reference: str) -> bool:
    others = PaymentOrder.objects.exclude(pk=order.pk)
    return others.filter(operator=order.operator, provider_reference=reference).exists()


def mark_pending(order_id: int, *, provider_reference: str = "") -> PaymentOrder:
    """Paiement lancé chez l'opérateur. Sans effet s'il est déjà lancé ou confirmé."""
    if provider_reference:
        _check_reference(provider_reference)
    with transaction.atomic(durable=True):
        order = _lock(order_id)
        if order.status in _PAID_STATES:  # confirmation arrivée avant la réponse d'initiation
            return order
        if order.status == _Status.PENDING and provider_reference in (
            "",
            order.provider_reference,
        ):
            if not order.is_due():
                return order
        stale = order.is_due() or order.status == _Status.EXPIRED
        if stale:
            if order.status != _Status.EXPIRED:
                order.transition_to(_Status.EXPIRED)
        else:
            if provider_reference and _reference_taken(order, provider_reference):
                raise PaymentReferenceConflictError()
            order.transition_to(_Status.PENDING)
            order.provider_reference = provider_reference
            order.save(update_fields=["provider_reference"])
    if stale:
        raise OrderExpiredError()
    return order


def _paid_anomaly(order: PaymentOrder, amount: int, reference: str) -> str | None:
    if amount != order.amount:
        return PaymentAnomaly.Kind.AMOUNT_MISMATCH
    if order.status in _PAID_STATES:
        same = order.provider_reference == reference
        return None if same else PaymentAnomaly.Kind.SECOND_PAYMENT
    if _reference_taken(order, reference):
        return PaymentAnomaly.Kind.REFERENCE_REUSED
    return None


def _confirm(order: PaymentOrder, reference: str) -> None:
    """Argent débité : la commande passe à « payée », même expirée ou échouée (`paid_late`)."""
    if order.is_due():
        order.transition_to(_Status.EXPIRED)
    elif order.status == _Status.CREATED:
        order.transition_to(_Status.PENDING)
    order.provider_reference = reference
    order.save(update_fields=["provider_reference"])
    order.transition_to(_Status.PAID)
    publish_event(EVENT_ORDER_PAID, {"version": EVENT_VERSION, "order_id": order.pk})
    if order.paid_late:
        logger.warning("payment_paid_late order=%s", order.pk)


def mark_paid(order_id: int, *, amount: int, provider_reference: str) -> PaymentOrder:
    """Confirmation de l'opérateur, montant contrôlé. Rejouable avec la même référence. Une
    confirmation incohérente est enregistrée (`PaymentAnomaly`) puis refusée."""
    _check_reference(provider_reference)
    with transaction.atomic(durable=True):
        order = _lock(order_id)
        kind = _paid_anomaly(order, amount, provider_reference)
        if kind is not None:
            PaymentAnomaly.objects.get_or_create(
                order=order, kind=kind, provider_reference=provider_reference, amount=amount
            )
        elif order.status not in _PAID_STATES:
            _confirm(order, provider_reference)
    if kind is None:
        return order
    logger.error("payment_anomaly order=%s kind=%s", order_id, kind)
    if kind == PaymentAnomaly.Kind.AMOUNT_MISMATCH:
        raise PaymentAmountMismatchError()
    raise PaymentReferenceConflictError()


def mark_failed(order_id: int) -> PaymentOrder:
    """Paiement refusé ou abandonné. Sans effet si la commande a déjà échoué ou expiré."""
    with transaction.atomic(durable=True):
        order = _lock(order_id)
        if order.is_due():
            order.transition_to(_Status.EXPIRED)
        elif order.status not in (_Status.FAILED, _Status.EXPIRED):
            order.transition_to(_Status.FAILED)
    return order
