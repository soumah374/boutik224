"""Coût estimé des SMS (BE-066) : prix unitaire réglé par fournisseur, fois les SMS acceptés.

Une estimation : un SMS long, facturé en plusieurs parties, compte pour un.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings

FREE_PROVIDERS = ("dev_file", "memory")  # rien n'est envoyé


@dataclass(frozen=True)
class SmsSpending:
    sent: int
    cost: int | None  # GNF ; nul : un fournisseur utilisé n'a pas de prix
    providers_without_price: list[str]


def spending(accepted: Mapping[str, int]) -> SmsSpending:
    """`accepted` : nombre de SMS par fournisseur. Arrondi une fois, sur le total."""
    prices: Mapping[str, Decimal] = settings.SMS_UNIT_PRICES_GNF
    paid = {name: count for name, count in accepted.items() if name not in FREE_PROVIDERS}
    unknown = sorted(name for name in paid if name not in prices)
    cost = None
    if not unknown:
        total = sum((prices[name] * count for name, count in paid.items()), Decimal(0))
        cost = int(total.quantize(Decimal(1), rounding=ROUND_HALF_UP))
    return SmsSpending(sum(accepted.values()), cost, unknown)
