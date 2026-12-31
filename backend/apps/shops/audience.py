"""Fréquentation des vitrines (BE-031) : vues, clics « appeler » et « WhatsApp ».

1. La requête range l'empreinte du visiteur dans un ensemble Redis propre au jour, à la vitrine et
   au type : un visiteur déjà présent ne compte pas deux fois. Elle n'écrit rien en base.
2. Chaque minute, `publish_totals` publie dans l'outbox le TOTAL du jour des ensembles modifiés, en
   un événement groupé. Un total rejoué ou en retard est sans effet, et une publication manquée est
   rattrapée par la suivante.
3. Le worker enregistre ces totaux (`record_totals`).

Aucun visiteur n'est enregistré : l'événement et la base ne portent que la vitrine, le type, le
jour et le total. Les empreintes disparaissent en 48 heures et ne permettent pas de rapprocher deux
visites (jour, vitrine et type entrent dans leur calcul).
"""

from __future__ import annotations

import logging
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

import redis
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.core.client_ip import ip_bucket
from apps.core.crypto import blind_index
from apps.core.exceptions import RateLimitedError
from apps.core.outbox import publish_event
from apps.core.periods import Period
from apps.core.rate_limit import hit
from apps.core.redis_client import get_redis

from .models import Shop, ShopDailyStat

logger = logging.getLogger(__name__)

EVENT_COUNTED = "shop.audience_counted"
HOUR_SECONDS = 3_600
KEEP_SECONDS = 2 * 86_400  # le jour même, plus la marge d'une publication en retard
PENDING_KEY = "shop:audience:pending"  # ensembles modifiés depuis la dernière publication
BATCH_SIZE = 200  # compteurs par événement

Total = tuple[int, str, str, int]  # vitrine, type, jour, visiteurs


@dataclass(frozen=True)
class Visitor:
    """Compte connecté, sinon adresse et navigateur : les abonnés mobiles partagent une adresse."""

    user_id: int | None
    client_ip: str
    user_agent: str

    @property
    def address(self) -> str:
        return ip_bucket(self.client_ip)

    def identity(self) -> str:
        if self.user_id is not None:
            return f"user:{self.user_id}"
        return f"anonymous:{self.address}:{self.user_agent}"


def _visitors_key(counter: str) -> str:
    return f"shop:audience:visitors:{counter}"


def _within_address_cap(counter: str, visitor: Visitor) -> bool:
    """Plafond de visiteurs anonymes par adresse : changer de navigateur suffirait sinon à gonfler
    un compteur."""
    if visitor.user_id is not None:
        return True
    return hit(
        f"shop:audience:address:{blind_index(f'audience:{counter}:address:{visitor.address}')}",
        limit=int(settings.SHOP_AUDIENCE_ADDRESS_DAILY_LIMIT),
        window_seconds=KEEP_SECONDS,
    ).allowed


def _enforce_quota(visitor: Visitor) -> None:
    result = hit(
        f"shop:audience:quota:ip:{blind_index(visitor.address)}",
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
    counter = f"{day.isoformat()}:{shop.pk}:{kind}"
    key = _visitors_key(counter)
    fingerprint = blind_index(f"audience:{counter}:{visitor.identity()}")
    try:
        if get_redis().sismember(key, fingerprint):
            return
        if not _within_address_cap(counter, visitor):
            return
        _enforce_quota(visitor)
        pipe = get_redis().pipeline(transaction=True)
        pipe.sadd(key, fingerprint)
        pipe.expire(key, KEEP_SECONDS)
        pipe.sadd(PENDING_KEY, counter)
        pipe.expire(PENDING_KEY, KEEP_SECONDS)
        pipe.execute()
    except redis.RedisError:
        logger.error("shop_audience_unavailable")


def _total_of(counter: str) -> Total:
    day, shop_id, kind = counter.split(":")
    return int(shop_id), kind, day, int(get_redis().scard(_visitors_key(counter)))


def _take_pending() -> list[str]:
    return [str(item) for item in get_redis().spop(PENDING_KEY, BATCH_SIZE) or ()]


def publish_totals() -> int:
    """Publie les totaux modifiés. Un compteur quitte la liste AVANT la lecture de son total : une
    visite simultanée l'y remet. Il y revient aussi si la publication échoue. Le passage se limite à
    ce qui attendait à son début : un trafic continu ne le prolonge pas."""
    published = 0
    waiting = int(get_redis().scard(PENDING_KEY))
    while published < waiting and (counters := _take_pending()):
        try:
            totals = sorted(_total_of(counter) for counter in counters)
            with transaction.atomic():
                publish_event(EVENT_COUNTED, {"counts": [list(total) for total in totals]})
        except Exception:
            get_redis().sadd(PENDING_KEY, *counters)
            raise
        published += len(counters)
    return published


@transaction.atomic
def record_totals(counts: Sequence[Sequence[int | str]]) -> None:
    """Appelée par le consommateur. Le verrou des vitrines (toujours dans le même ordre) fait
    attendre la suppression du compte, qui efface ces chiffres, et les autres lots."""
    totals = {
        (int(shop_id), str(kind), date.fromisoformat(str(day))): int(count)
        for shop_id, kind, day, count in counts
    }
    shops = Shop.objects.select_for_update(no_key=True).exclude(status=Shop.Status.CLOSED)
    open_ids = set(
        shops.filter(pk__in={key[0] for key in totals}).order_by("pk").values_list("pk", flat=True)
    )
    known = {
        (row.shop_id, row.kind, row.day): row.count
        for row in ShopDailyStat.objects.filter(
            shop_id__in=open_ids, day__in={key[2] for key in totals}
        )
    }
    ShopDailyStat.objects.bulk_create(
        [
            ShopDailyStat(shop_id=key[0], kind=key[1], day=key[2], count=count)
            for key, count in totals.items()
            if key[0] in open_ids and count > known.get(key, 0)  # jamais à la baisse
        ],
        update_conflicts=True,
        unique_fields=["shop", "day", "kind"],
        update_fields=["count"],
    )


@dataclass(frozen=True)
class Audience:
    first_day: date
    last_day: date
    totals: dict[str, int]
    days: Sequence[dict[str, object]]  # jours avec au moins une interaction


def audience_of(shop_id: int, period: Period) -> Audience:
    first_day, last_day = period.first_day, period.last_day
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
