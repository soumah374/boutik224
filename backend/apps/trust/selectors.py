"""Lectures des transactions.

Les chiffres d'activité (BE-060, à reprendre par BE-066) sont définis ici et nulle part ailleurs.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from django.db.models import Aggregate, Avg, Count, Q, QuerySet

from apps.core.periods import Period

from .models import Dispute, Review, Transaction


def transactions_of_client(client_id: int) -> QuerySet[Transaction]:
    return Transaction.objects.filter(client_id=client_id).select_related("dispute", "review")


def transactions_of_shop(shop_id: int) -> QuerySet[Transaction]:
    return Transaction.objects.filter(shop_id=shop_id)


def open_disputes() -> QuerySet[Dispute]:
    """File de modération (BE-063), la plus ancienne d'abord."""
    return (
        Dispute.objects.filter(status=Dispute.Status.OPEN)
        .select_related("transaction")
        .order_by("pk")
    )


def visible_reviews(shop_id: int) -> QuerySet[Review]:
    return Review.objects.filter(shop_id=shop_id, status__in=Review.VISIBLE)


def confirmed_visits() -> QuerySet[Transaction]:
    """Passages qui comptent : ni en attente, ni expirés, ni annulés ; datés de `confirmed_at`."""
    return Transaction.objects.filter(status=Transaction.Status.CONFIRMED)


def counted_reviews() -> QuerySet[Review]:
    """Avis qui comptent : affichés, donc ni masqués ni retirés ; datés de `created_at`."""
    return Review.objects.filter(status__in=Review.VISIBLE)


@dataclass(frozen=True)
class Activity:
    transactions: int
    reviews: int
    review_average: float | None  # nul sans avis


def shop_activity(shop_id: int, periods: Sequence[Period]) -> list[Activity]:
    """Passages et avis d'une vitrine pour chaque période, en deux requêtes en tout."""
    since = min(period.start for period in periods)
    until = max(period.end for period in periods)
    visit_counts = {
        f"p{index}": Count(
            "pk", filter=Q(confirmed_at__gte=period.start, confirmed_at__lt=period.end)
        )
        for index, period in enumerate(periods)
    }
    visits = (
        confirmed_visits()
        .filter(shop_id=shop_id, confirmed_at__gte=since, confirmed_at__lt=until)
        .aggregate(**visit_counts)
    )
    review_figures: dict[str, Aggregate] = {}
    for index, period in enumerate(periods):
        given = Q(created_at__gte=period.start, created_at__lt=period.end)
        review_figures[f"count{index}"] = Count("pk", filter=given)
        review_figures[f"average{index}"] = Avg("rating", filter=given)
    reviews = (
        counted_reviews()
        .filter(shop_id=shop_id, created_at__gte=since, created_at__lt=until)
        .aggregate(**review_figures)
    )
    return [
        Activity(
            transactions=visits[f"p{index}"],
            reviews=reviews[f"count{index}"],
            review_average=_rounded(reviews[f"average{index}"]),
        )
        for index in range(len(periods))
    ]


def _rounded(average: float | None) -> float | None:
    return None if average is None else round(float(average), 2)


def visited_shop_ids(period: Period) -> QuerySet[Transaction, int]:
    """Vitrines avec un passage confirmé pendant la période (sous-requête, BE-066)."""
    visits = confirmed_visits().filter(confirmed_at__gte=period.start, confirmed_at__lt=period.end)
    return visits.values_list("shop_id", flat=True).distinct()


def review_totals(periods: Sequence[Period]) -> list[tuple[int, float | None]]:
    """Nombre et moyenne des avis de toute la plateforme pour chaque période, en une requête."""
    figures: dict[str, Aggregate] = {}
    for index, period in enumerate(periods):
        given = Q(created_at__gte=period.start, created_at__lt=period.end)
        figures[f"count{index}"] = Count("pk", filter=given)
        figures[f"average{index}"] = Avg("rating", filter=given)
    found = (
        counted_reviews()
        .filter(
            created_at__gte=min(p.start for p in periods),
            created_at__lt=max(p.end for p in periods),
        )
        .aggregate(**figures)
    )
    return [
        (found[f"count{index}"], _rounded(found[f"average{index}"]))
        for index in range(len(periods))
    ]
