"""Fréquentation des vitrines (BE-031) : vues, clics « appeler » et « WhatsApp ».

La requête ne fait que reconnaître un visiteur déjà compté dans la journée (Redis) et publier un
événement ; le worker incrémente. Aucun visiteur n'est enregistré : l'événement et la base ne
portent que la vitrine, le type et le jour, et Redis une empreinte qui disparaît en 24 heures.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta

import redis
from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.accounts.models import User
from apps.core.client_ip import ip_bucket
from apps.core.crypto import blind_index
from apps.core.exceptions import RateLimitedError
from apps.core.outbox import publish_event
from apps.core.rate_limit import hit
from apps.core.redis_client import get_redis

from .models import Shop, ShopDailyStat

logger = logging.getLogger(__name__)

EVENT_INTERACTION = "shop.interaction"
DAY_SECONDS = 86_400
HOUR_SECONDS = 3_600


@dataclass(frozen=True)
class Visitor:
    """Compte connecté, sinon adresse et navigateur : les abonnés mobiles partagent une adresse."""

    user_id: int | None
    client_ip: str
    user_agent: str

    def fingerprint(self) -> str:
        if self.user_id is not None:
            return blind_index(f"user:{self.user_id}")
        return blind_index(f"anonymous:{ip_bucket(self.client_ip)}:{self.user_agent}")


def _first_today(shop_id: int, kind: str, day: date, visitor: Visitor) -> bool:
    key = f"shop:audience:{day.isoformat()}:{shop_id}:{kind}:{visitor.fingerprint()}"
    return bool(get_redis().set(key, 1, nx=True, ex=DAY_SECONDS))


def _enforce_quota(client_ip: str) -> None:
    result = hit(
        f"shop:audience:quota:ip:{blind_index(ip_bucket(client_ip))}",
        limit=int(settings.SHOP_AUDIENCE_IP_LIMIT),
        window_seconds=HOUR_SECONDS,
    )
    if not result.allowed:
        raise RateLimitedError(retry_after=result.retry_after)


def record_interaction(shop: Shop, kind: str, visitor: Visitor) -> None:
    """Compte ce visiteur une fois par jour, vitrine et type ; jamais le propriétaire. Sans Redis,
    rien n'est compté : un chiffre manquant vaut mieux qu'un chiffre gonflé."""
    if visitor.user_id == shop.owner_id:
        return
    day = timezone.now().date()  # Conakry est à l'heure UTC
    try:
        _enforce_quota(visitor.client_ip)
        if not _first_today(shop.pk, kind, day, visitor):
            return
    except redis.RedisError:
        logger.error("shop_audience_unavailable")
        return
    publish_event(EVENT_INTERACTION, {"shop_id": shop.pk, "kind": kind, "day": day.isoformat()})


@transaction.atomic
def count_interaction(shop_id: int, kind: str, day: date) -> None:
    """Appelée par le consommateur, une fois par événement. Le verrou de la vitrine fait attendre
    la suppression du compte, qui efface ces chiffres."""
    shop = Shop.objects.select_for_update().filter(pk=shop_id).first()
    if shop is None or shop.status == Shop.Status.CLOSED:
        return
    stat, _ = ShopDailyStat.objects.get_or_create(shop=shop, day=day, kind=kind)
    ShopDailyStat.objects.filter(pk=stat.pk).update(count=F("count") + 1)


@dataclass(frozen=True)
class Audience:
    first_day: date
    last_day: date
    totals: dict[str, int]
    days: Sequence[dict[str, object]]  # jours avec au moins une interaction


def audience_of(shop_id: int, days: int) -> Audience:
    last_day = timezone.now().date()
    first_day = last_day - timedelta(days=days - 1)
    empty = {str(kind): 0 for kind in ShopDailyStat.Kind.values}
    totals = dict(empty)
    by_day: dict[date, dict[str, int]] = defaultdict(lambda: dict(empty))
    rows = ShopDailyStat.objects.filter(shop_id=shop_id, day__range=(first_day, last_day))
    for day, kind, count in rows.order_by("day").values_list("day", "kind", "count"):
        by_day[day][kind] = count
        totals[kind] += count
    return Audience(
        first_day=first_day,
        last_day=last_day,
        totals=totals,
        days=[{"day": day, **counts} for day, counts in by_day.items()],
    )


def visitor_of(user: object, client_ip: str, user_agent: str) -> Visitor:
    user_id = user.pk if isinstance(user, User) else None
    return Visitor(user_id=user_id, client_ip=client_ip, user_agent=user_agent)
