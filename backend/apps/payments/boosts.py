"""Service rendu par une commande de boost (BE-048) : activation, attente, remboursement, fin.

L'annonce n'est modifiée que par `apps.listings.boost_services`.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from time import monotonic
from typing import cast

from django.db import transaction
from django.db.models import F, Model, Q
from django.utils import timezone

from apps.accounts.models import User
from apps.core import journal, parameters
from apps.core.notifications import services as notification_services
from apps.core.outbox import publish_event
from apps.listings import boost_services

from . import selectors
from .boost_zone import refund_if_commune_closed, require_refund
from .errors import CommuneHasBoostsError, RefundForbiddenError, RefundNotDueError
from .models import BoostState, PaymentOrder, Product
from .services import EVENT_VERSION, lock_order

logger = logging.getLogger(__name__)

EVENT_BOOST_ACTIVATED = "payment.boost_activated"
BOOST_BATCH_SIZE = 200
BOOST_SWEEP_MAX_SECONDS = 45  # sous la période de beat
_Status = PaymentOrder.Status


def activation_windows() -> parameters.Schedule:
    """Attentes successives ; celle d'une commande est en vigueur à son paiement."""
    return parameters.schedule(parameters.BOOST_ACTIVATION)


def _window(order: PaymentOrder, windows: parameters.Schedule | None = None) -> timedelta:
    # `paid_at` est garanti par la contrainte paymentorder_paid_has_receipt.
    return (windows or activation_windows()).at(cast(datetime, order.paid_at))


def activation_deadline(
    order: PaymentOrder, windows: parameters.Schedule | None = None
) -> datetime:
    """Au-delà, un boost qui n'a pas pu démarrer est à rembourser."""
    if order.activation_deadline:
        return order.activation_deadline
    return cast(datetime, order.paid_at) + _window(order, windows)


def boost_state(order: PaymentOrder) -> str | None:
    """Où en est le service d'une commande payée, tel que l'acheteur le lit ; nul avant."""
    if order.status == _Status.PAID:
        return BoostState.WAITING if order.refund_due_at is None else BoostState.TO_REFUND
    states: dict[str, str] = {
        _Status.SERVICE_ACTIVATED: BoostState.ACTIVE,
        _Status.COMPLETED: BoostState.COMPLETED,
        _Status.REFUNDED: BoostState.REFUNDED,
    }
    return states.get(order.status)


@transaction.atomic
def activate_boost(order_id: int) -> None:
    """Applique le boost d'une commande payée, une seule fois : la commande et l'annonce changent
    dans la même transaction, sous le verrou de la commande (puis de l'annonce). Sans effet dans
    tout autre état (événement rejoué) ; annonce non boostable : la commande reste payée, jusqu'à
    son échéance, puis à rembourser à la main."""
    order = lock_order(order_id)
    if order.status != _Status.PAID or order.product != Product.LISTING_BOOST:
        return
    if order.refund_due_at is not None or refund_if_commune_closed(order):
        return
    deadline = activation_deadline(order)
    attempt = boost_services.start_boost(
        cast(int, order.target_id),  # un boost a toujours une annonce et une commune
        commune_id=cast(int, order.commune_id),
        duration=timedelta(days=order.duration_days),
        not_after=deadline,
    )
    if attempt.result == boost_services.BoostResult.STARTED:
        order.transition_to(_Status.SERVICE_ACTIVATED)
        publish_event(EVENT_BOOST_ACTIVATED, {"version": EVENT_VERSION, "order_id": order.pk})
    elif attempt.result == boost_services.BoostResult.OTHER_ZONE:
        _postpone_deadline(order, deadline, cast(datetime, attempt.ends_at))
    elif attempt.result != boost_services.BoostResult.UNAVAILABLE:
        require_refund(order)


def _postpone_deadline(order: PaymentOrder, deadline: datetime, blocked_until: datetime) -> None:
    """L'attente d'un boost d'une autre commune ne condamne pas la commande : l'échéance repart
    de la fin de ce boost."""
    later = blocked_until + _window(order)
    if later > deadline:
        order.activation_deadline = later
        order.save(update_fields=["activation_deadline"])


def mark_refunded(actor: User, order_id: int) -> PaymentOrder:
    """Constate un remboursement fait à la main chez l'opérateur (aucun appel ici), pour une
    commande de la liste « à rembourser ». Administrateurs seuls ; rejouable."""
    if not (actor.is_active and (actor.is_superuser or actor.role == User.Role.ADMIN)):
        raise RefundForbiddenError()
    with transaction.atomic():
        order = lock_order(order_id)
        if order.status == _Status.REFUNDED:
            return order
        if order.status != _Status.PAID or order.refund_due_at is None:
            raise RefundNotDueError()
        order.transition_to(_Status.REFUNDED)
        journal.record(
            actor.pk,
            journal.Action.BOOST_REFUNDED,
            target_type="order",
            target_id=order.pk,
            details={"amount": order.amount},
        )
    logger.info("payment_order_refunded order=%s by=%s", order.pk, actor.pk)
    return order


def _open_orders_in(commune_id: int) -> int:
    """Commandes qui peuvent encore démarrer un boost : encore payables (ou paiement en cours), et
    payées en attente. Échues, échouées ou à rembourser : non."""
    payable = Q(status__in=PaymentOrder.OPEN_STATES, expires_at__gt=timezone.now())
    waiting = Q(status=_Status.PAID, refund_due_at__isnull=True)
    return PaymentOrder.objects.filter(
        payable | waiting, product=Product.LISTING_BOOST, commune_id=commune_id
    ).count()


def guard_commune_deactivation(commune: Model) -> None:
    """Refuse de désactiver une commune où un boost payé court ou peut démarrer : son temps
    s'écoulerait sans mettre l'annonce en tête.

    Les commandes sont lues AVANT les annonces : une activation fait passer le boost des unes aux
    autres en une transaction, il est donc vu au moins une fois. Aucun verrou sur les commandes
    ni les annonces : pas d'interblocage avec l'activation."""
    orders = _open_orders_in(commune.pk)
    count = orders + boost_services.count_in_commune(commune.pk)
    if count:
        raise CommuneHasBoostsError(count)


def notify_buyer(order_id: int, template: str) -> None:
    """Une notification par commande et par modèle, sans donnée personnelle ni montant."""
    order = selectors.order_by_id(order_id)
    if order is not None:
        notification_services.notify(order.buyer_id, template, {}, f"{template}:{order.pk}")


def process_boosts() -> None:
    """Passage périodique : termine les commandes dont le boost est fini, et reprend les commandes
    payées en attente. Une commande par transaction, les plus anciennement vues d'abord."""
    now = timezone.now()
    due = PaymentOrder.objects.filter(
        Q(boost_checked_at__isnull=True) | Q(boost_checked_at__lt=now),
        product=Product.LISTING_BOOST,
        status__in=(_Status.PAID, _Status.SERVICE_ACTIVATED),
        refund_due_at__isnull=True,
    ).order_by(F("boost_checked_at").asc(nulls_first=True), "pk")
    deadline = monotonic() + BOOST_SWEEP_MAX_SECONDS
    while monotonic() < deadline:
        ids = list(due.values_list("pk", flat=True)[:BOOST_BATCH_SIZE])
        for order_id in ids:
            _process_boost(order_id)
        if len(ids) < BOOST_BATCH_SIZE:
            return


def _process_boost(order_id: int) -> None:
    try:
        with transaction.atomic():
            activate_boost(order_id)
            _complete_boost(order_id)
    except Exception as error:
        # Identifiant et type seuls ; la commande est notée vue : elle ne bloque pas les autres.
        logger.error("payment_boost_failed order=%s error=%s", order_id, type(error).__name__)
    PaymentOrder.objects.filter(pk=order_id).update(boost_checked_at=timezone.now())


def _complete_boost(order_id: int) -> None:
    order = lock_order(order_id)
    if order.status != _Status.SERVICE_ACTIVATED:
        return
    running = boost_services.current_boost(cast(int, order.target_id))
    if running is None or running.commune_id != order.commune_id:
        order.transition_to(_Status.COMPLETED)
