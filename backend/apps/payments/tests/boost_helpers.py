"""Données communes aux tests du boost (BE-048) : tout passe par les services."""

import uuid
from datetime import UTC, datetime, timedelta

from apps.core.events import handlers_for
from apps.listings import tasks as listing_tasks
from apps.listings.models import Listing
from apps.payments import services
from apps.payments import tasks as payment_tasks
from apps.payments.models import PaymentOrder, Tariff
from apps.referentials.tests.factories import CommuneFactory

from .factories import TariffFactory
from .helpers import published_listing

T0 = datetime(2027, 1, 4, 12, 0, tzinfo=UTC)
WEEK = timedelta(days=7)


def day(days: float, **delta) -> datetime:
    return T0 + timedelta(days=days, **delta)


def order_for(listing, zone, days: int = 7) -> PaymentOrder:
    if not Tariff.objects.filter(duration_days=days).exists():
        TariffFactory(duration_days=days, effective_from=day(-400))
    order, _ = services.create_order(
        listing.shop.owner,
        idempotency_key=uuid.uuid4(),
        product="listing_boost",
        listing_id=listing.pk,
        duration_days=days,
        commune=zone.code,
        operator="orange_money",
    )
    return order


def confirm(order) -> PaymentOrder:
    return services.mark_paid(order.pk, amount=order.amount, provider_reference=f"TX-{order.pk}")


def deliver_paid(order) -> None:
    """Ce que fait le worker à la réception de `payment.order_paid`."""
    for handler in handlers_for("payment.order_paid"):
        handler(str(uuid.uuid4()), {"version": 1, "order_id": order.pk})


def boosted(zone=None, days: int = 7):
    """(annonce, commande) : boost payé et activé."""
    listing = published_listing()
    order = order_for(listing, zone or CommuneFactory(), days)
    confirm(order)
    deliver_paid(order)
    return reload(listing), reload_order(order)


def reload(listing) -> Listing:
    return Listing.objects.select_related("shop__owner").get(pk=listing.pk)


def reload_order(order) -> PaymentOrder:
    return PaymentOrder.objects.get(pk=order.pk)


def sweep() -> None:
    """Un passage des deux tâches périodiques du boost."""
    listing_tasks.sync_listing_boosts()
    payment_tasks.process_boosts()
