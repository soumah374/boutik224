"""Boost payé qui ne démarrera pas : commande à rembourser, commune visée désactivée comprise.

Appelé à la confirmation du paiement (`services`) et au démarrage du boost (`boosts`), toujours
sous le verrou de la commande."""

from __future__ import annotations

import logging
from typing import cast

from django.utils import timezone

from apps.core.outbox import publish_event
from apps.referentials import selectors as referential_selectors

from .models import PaymentOrder, Product

logger = logging.getLogger(__name__)

EVENT_BOOST_REFUND_DUE = "payment.boost_refund_due"
_EVENT_VERSION = 1


def require_refund(order: PaymentOrder) -> None:
    """La commande reste « payée » et entre dans la liste « à rembourser »."""
    order.refund_due_at = timezone.now()
    order.save(update_fields=["refund_due_at"])
    publish_event(EVENT_BOOST_REFUND_DUE, {"version": _EVENT_VERSION, "order_id": order.pk})
    logger.warning("payment_boost_refund_due order=%s", order.pk)


def refund_if_commune_closed(order: PaymentOrder) -> bool:
    """Vrai si la commune visée est désactivée : la commande est alors à rembourser, même si la
    commune est réactivée ensuite. La commune reste verrouillée jusqu'à la fin de la transaction :
    une désactivation en cours est attendue, la suivante attend et voit la commande."""
    if order.product != Product.LISTING_BOOST:
        return False
    # Un boost a toujours une commune.
    if referential_selectors.share_lock_commune_is_active(cast(int, order.commune_id)):
        return False
    require_refund(order)
    return True
