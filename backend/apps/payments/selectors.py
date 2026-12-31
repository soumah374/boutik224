"""Lectures des paiements."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from django.db.models import Case, CharField, Exists, F, OuterRef, Q, QuerySet, Sum, Value, When
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.core.periods import Period

from .models import PaymentOrder, Tariff


def orders_of(buyer_id: int) -> QuerySet[PaymentOrder]:
    return PaymentOrder.objects.filter(buyer_id=buyer_id).select_related("commune")


def order_of(buyer_id: int, order_id: int) -> PaymentOrder | None:
    return orders_of(buyer_id).filter(pk=order_id).first()


def order_by_key(buyer_id: int, idempotency_key: uuid.UUID) -> PaymentOrder | None:
    return orders_of(buyer_id).filter(idempotency_key=idempotency_key).first()


def _latest_tariffs(rows: QuerySet[Tariff], at: datetime) -> QuerySet[Tariff]:
    """Par offre (produit, durée, commune), la dernière ligne entrée en effet à `at`, sans les
    tarifs annulés avant leur date. Elle peut avoir été retirée depuis : voir `_sold`."""
    cancelled = Q(withdrawal__withdrawn_at__lt=F("effective_from"))
    return (
        rows.filter(effective_from__lte=at)
        .exclude(pk__in=Tariff.objects.filter(cancelled).values("pk"))
        .select_related("withdrawal")
        .order_by("product", "duration_days", "commune_id", "-effective_from")
        .distinct("product", "duration_days", "commune_id")
    )


def _sold(tariff: Tariff, at: datetime) -> bool:
    withdrawal = getattr(tariff, "withdrawal", None)
    return withdrawal is None or withdrawal.withdrawn_at > at


def offer_lines(*, product: str, duration_days: int, commune_id: int | None) -> QuerySet[Tariff]:
    """Toutes les lignes de cette offre exacte (`commune_id` nul : le général)."""
    rows = Tariff.objects.filter(product=product, duration_days=duration_days)
    if commune_id is None:
        return rows.filter(commune__isnull=True)
    return rows.filter(commune_id=commune_id)


def offer_tariff(
    *, product: str, duration_days: int, commune_id: int | None, at: datetime
) -> Tariff | None:
    """Tarif de cette offre exacte (`commune_id` nul : le général), sans repli."""
    rows = offer_lines(product=product, duration_days=duration_days, commune_id=commune_id)
    found = _latest_tariffs(rows, at).first()
    return found if found is not None and _sold(found, at) else None


def tariffs_for_commune(
    product: str, commune_id: int, *, at: datetime, duration_days: int | None = None
) -> list[Tariff]:
    """Prix applicables dans la commune, un par durée, la plus courte d'abord : le sien s'il
    existe, sinon le général."""
    rows = Tariff.objects.filter(
        Q(commune__isnull=True) | Q(commune_id=commune_id), product=product
    ).select_related("commune")
    if duration_days is not None:
        rows = rows.filter(duration_days=duration_days)
    found: dict[int, Tariff] = {}
    for tariff in _latest_tariffs(rows, at):
        if not _sold(tariff, at):
            continue
        if tariff.commune_id is not None or tariff.duration_days not in found:
            found[tariff.duration_days] = tariff
    return [found[days] for days in sorted(found)]


def tariff_in_force(
    product: str, *, duration_days: int, commune_id: int | None, at: datetime
) -> Tariff | None:
    """Tarif applicable à l'instant `at` : celui de la commune s'il existe, sinon le général ;
    dans les deux cas le dernier entré en effet, s'il n'est pas retiré."""
    if commune_id is None:
        return offer_tariff(product=product, duration_days=duration_days, commune_id=None, at=at)
    found = tariffs_for_commune(product, commune_id, at=at, duration_days=duration_days)
    return found[0] if found else None


class TariffState:
    UPCOMING = "upcoming"
    IN_FORCE = "in_force"
    PAST = "past"
    WITHDRAWN = "withdrawn"
    ALL = (UPCOMING, IN_FORCE, PAST, WITHDRAWN)


def tariffs_with_state(state: str | None = None) -> QuerySet[Tariff]:
    """Toutes les lignes, chacune avec son état à cet instant (`state`)."""
    now = timezone.now()
    newer = (
        Tariff.objects.annotate(zone=Coalesce("commune_id", 0))
        .filter(
            product=OuterRef("product"),
            duration_days=OuterRef("duration_days"),
            zone=OuterRef("zone"),
            effective_from__gt=OuterRef("effective_from"),
            effective_from__lte=now,
        )
        .exclude(
            pk__in=Tariff.objects.filter(withdrawal__withdrawn_at__lt=F("effective_from")).values(
                "pk"
            )
        )
    )
    rows = (
        Tariff.objects.annotate(zone=Coalesce("commune_id", 0))
        .annotate(
            state=Case(
                When(withdrawal__isnull=False, then=Value(TariffState.WITHDRAWN)),
                When(effective_from__gt=now, then=Value(TariffState.UPCOMING)),
                When(Exists(newer), then=Value(TariffState.PAST)),
                default=Value(TariffState.IN_FORCE),
                output_field=CharField(),
            )
        )
        .select_related("commune", "withdrawal")
    )
    return rows if state is None else rows.filter(state=state)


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


@dataclass(frozen=True)
class Revenue:
    collected: int  # GNF
    refunded: int

    @property
    def net(self) -> int:
        return self.collected - self.refunded


def revenue(periods: Sequence[Period]) -> tuple[list[Revenue], int]:
    """Encaissé (daté du paiement, remboursé depuis compris) et remboursé (daté du remboursement :
    `refunded` est final, `status_changed_at` ne bouge plus) pour chaque période, puis les sommes
    à rembourser aujourd'hui. En une requête."""
    paid = Q(status__in=PaymentOrder.PAID_STATES)
    refunded = Q(status=PaymentOrder.Status.REFUNDED)
    due = Q(status=PaymentOrder.Status.PAID, refund_due_at__isnull=False)
    sums = {
        "due": Sum("amount", filter=due, default=0),
    }
    for index, p in enumerate(periods):
        sums[f"collected{index}"] = Sum(
            "amount", filter=paid & Q(paid_at__gte=p.start, paid_at__lt=p.end), default=0
        )
        sums[f"refunded{index}"] = Sum(
            "amount",
            filter=refunded & Q(status_changed_at__gte=p.start, status_changed_at__lt=p.end),
            default=0,
        )
    found = PaymentOrder.objects.filter(paid).aggregate(**sums)
    return [
        Revenue(found[f"collected{index}"], found[f"refunded{index}"])
        for index in range(len(periods))
    ], found["due"]
