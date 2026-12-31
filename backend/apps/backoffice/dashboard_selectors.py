"""Tableau de bord administrateur (BE-066, F-104) : assemblage des chiffres de chaque module.

Chaque chiffre est défini dans son module ; aucune donnée personnelle n'est lue.
"""

from dataclasses import dataclass

from apps.accounts import selectors as account_selectors
from apps.core import selectors as core_selectors
from apps.core import sms_pricing
from apps.core.periods import Period
from apps.listings import listing_selectors
from apps.payments import selectors as payment_selectors
from apps.shops import selectors as shop_selectors
from apps.trust import selectors as trust_selectors


@dataclass(frozen=True)
class Signups:
    total: int
    client: int
    pro: int
    ambassador: int


@dataclass(frozen=True)
class Figures:
    period: Period
    signups: Signups
    active_pros: int
    retention: float | None
    reviews: int
    review_average: float | None
    revenue: payment_selectors.Revenue
    sms: sms_pricing.SmsSpending


@dataclass(frozen=True)
class Dashboard:
    period: Figures
    previous: Figures
    active_shops: int
    refunds_due: int


def dashboard(days: int) -> Dashboard:
    """Période affichée et précédente. Cinq requêtes, quel que soit le volume."""
    current = Period.last(days)
    periods = [current, current.previous()]
    # La rétention de la période précédente demande l'activité de celle d'avant.
    activity = [
        [listing_selectors.publishing_shop_ids(p), trust_selectors.visited_shop_ids(p)]
        for p in (*periods, periods[-1].previous())
    ]
    active_shops, pros = shop_selectors.pro_activity(activity)
    signups = account_selectors.signups(periods)
    reviews = trust_selectors.review_totals(periods)
    revenues, refunds_due = payment_selectors.revenue(periods)
    sms = core_selectors.accepted_sms(periods)
    figures = [
        Figures(
            period=period,
            signups=Signups(total=sum(signups[i].values()), **signups[i]),
            active_pros=pros[i].active_pros,
            retention=pros[i].retention,
            reviews=reviews[i][0],
            review_average=reviews[i][1],
            revenue=revenues[i],
            sms=sms_pricing.spending(sms[i]),
        )
        for i, period in enumerate(periods)
    ]
    return Dashboard(figures[0], figures[1], active_shops=active_shops, refunds_due=refunds_due)
