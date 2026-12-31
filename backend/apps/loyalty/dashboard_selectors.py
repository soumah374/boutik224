"""Tableau de bord du professionnel (BE-060, F-80) : assemblage des chiffres de chaque module.

Il vit dans `loyalty` parce que ce module dépend déjà de `trust` et de `shops` : placé dans
`shops`, il créerait une dépendance dans l'autre sens. Chaque chiffre reste défini dans son
module ; seul « client fidèle » est défini ici.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from django.db.models import Count, Q

from apps.accounts.models import User
from apps.core.periods import Period
from apps.shops import audience as shop_audience
from apps.shops import services as shop_services
from apps.trust import selectors as trust_selectors

from . import services
from .models import Credit, Program

LOYAL_MIN_VISITS = 2


@dataclass(frozen=True)
class Figures:
    period: Period
    view: int
    call: int
    whatsapp: int
    transactions: int
    reviews: int
    review_average: float | None
    loyal_customers: int | None  # nul : la vitrine n'a jamais eu de programme de fidélité


@dataclass(frozen=True)
class Dashboard:
    period: Figures
    previous: Figures
    rating_average: float | None
    rating_count: int


def loyal_customers(shop_id: int, periods: Sequence[Period]) -> list[int]:
    """Pour chaque période, les clients du fichier (BE-044 : une carte, compte non supprimé) venus
    au moins deux fois à la fin de la période, dont une pendant celle-ci. En une requête."""
    visits = {
        f"total{index}": Q(transaction__confirmed_at__lt=p.end) for index, p in enumerate(periods)
    }
    for index, period in enumerate(periods):
        visits[f"during{index}"] = visits[f"total{index}"] & Q(
            transaction__confirmed_at__gte=period.start
        )
    per_card = (
        Credit.objects.filter(card__shop_id=shop_id, withdrawn_at=None)
        .filter(Q(card__client__isnull=True) | Q(card__client__anonymized_at__isnull=True))
        .values("card_id")
        .annotate(**{name: Count("pk", filter=during) for name, during in visits.items()})
    )
    found = per_card.aggregate(
        **{
            f"loyal{index}": Count(
                "card_id",
                filter=Q(**{f"total{index}__gte": LOYAL_MIN_VISITS, f"during{index}__gte": 1}),
            )
            for index in range(len(periods))
        }
    )
    return [found[f"loyal{index}"] for index in range(len(periods))]


def dashboard(actor: User, shop_id: int, days: int) -> Dashboard:
    """Propriétaire seul, même règle que la fréquentation. Nombre de requêtes constant."""
    services.check_managed_shop(actor, shop_id)
    current = Period.last(days)
    periods = [current, current.previous()]
    activities = trust_selectors.shop_activity(shop_id, periods)
    has_program = Program.objects.filter(shop_id=shop_id).exists()
    loyal = loyal_customers(shop_id, periods)
    figures = [
        Figures(
            period=period,
            **shop_audience.audience_of(shop_id, period).totals,
            transactions=activity.transactions,
            reviews=activity.reviews,
            review_average=activity.review_average,
            loyal_customers=count if has_program else None,
        )
        for period, activity, count in zip(periods, activities, loyal, strict=True)
    ]
    average, count = shop_services.rating_of(shop_id)
    return Dashboard(figures[0], figures[1], rating_average=average, rating_count=count)
