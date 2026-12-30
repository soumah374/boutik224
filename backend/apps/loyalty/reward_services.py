"""Utilisation et expiration des récompenses (BE-042).

Dans les deux cas la récompense emporte son coût, et lui seul : les passages en plus restent
(décision du 2026-12-30). Ordre des verrous : compte du professionnel, carte, récompense.
"""

import logging

from django.db import transaction
from django.db.models import F, OuterRef, QuerySet, Subquery
from django.db.models.functions import Greatest
from django.utils import timezone

from apps.accounts.models import User
from apps.core.outbox import publish_event

from . import cards, services
from .errors import RewardNotFoundError, RewardUnavailableError
from .models import REWARD_VALIDITY, Card, Credit, Reward

logger = logging.getLogger(__name__)

EVENT_USED = "loyalty.reward_used"
EVENT_VERSION = 1
EXPIRY_BATCH = 500


def usable_rewards(
    actor: User, shop_id: int, *, transaction_id: int | None = None
) -> QuerySet[Reward]:
    """Récompenses à remettre dans la vitrine de `actor`. `transaction_id` : celles du client qui
    vient de passer, sans avoir à le nommer."""
    services.check_managed_shop(actor, shop_id)
    last_visit = (
        Credit.objects.filter(card=OuterRef("card"), withdrawn_at=None)
        .order_by("-transaction__confirmed_at")
        .values("transaction__confirmed_at")[:1]
    )
    rows = Reward.objects.filter(
        card__shop_id=shop_id,
        status=Reward.Status.UNLOCKED,
        unlocked_at__gt=timezone.now() - REWARD_VALIDITY,
    )
    if transaction_id is not None:
        rows = rows.filter(card__credits__transaction_id=transaction_id)
    return rows.select_related("version").annotate(last_visit_at=Subquery(last_visit))


@transaction.atomic
def use_reward(actor: User, shop_id: int, reward_id: int) -> Reward:
    """Le professionnel remet la récompense : une seule fois, dans les 60 jours."""
    services.lock_managed_shop(actor, shop_id)
    card_id = (
        Reward.objects.filter(pk=reward_id, card__shop_id=shop_id)
        .values_list("card_id", flat=True)
        .first()
    )
    card = None if card_id is None else cards.lock_card(card_id)
    # Relue sous le verrou de la carte ; une fusion a pu la déplacer entre-temps.
    reward = None if card is None else Reward.objects.filter(pk=reward_id, card=card).first()
    if card is None or reward is None:
        raise RewardNotFoundError()
    if reward.status != Reward.Status.UNLOCKED or reward.expires_at <= timezone.now():
        raise RewardUnavailableError()
    reward.used_at = timezone.now()
    _settle(reward, card, Reward.Status.USED)
    publish_event(
        EVENT_USED,
        {
            "version": EVENT_VERSION,
            "reward_id": reward.pk,
            "card_id": card.pk,
            "shop_id": shop_id,
            "client_id": card.client_id,
        },
    )
    return reward


def _settle(reward: Reward, card: Card, status: str) -> None:
    """Retire le coût du solde ; s'il reste de quoi, la récompense suivante est débloquée."""
    reward.status = status
    reward.save(update_fields=["status", "used_at"])
    Card.objects.filter(pk=card.pk).update(balance=Greatest(F("balance") - reward.cost, 0))
    card.refresh_from_db(fields=["balance"])
    cards.unlock_reward(card)


def expire_rewards() -> int:
    """Passage périodique : récompenses de plus de 60 jours. Une carte en échec n'arrête pas les
    autres ; elle est reprise au passage suivant."""
    due = Reward.objects.filter(
        status=Reward.Status.UNLOCKED, unlocked_at__lte=timezone.now() - REWARD_VALIDITY
    )
    expired = 0
    for reward_id, card_id in due.order_by("unlocked_at").values_list("pk", "card_id")[
        :EXPIRY_BATCH
    ]:
        try:
            expired += _expire(reward_id, card_id)
        except Exception as exc:
            logger.error(
                "loyalty_reward_expiry_failed",
                extra={"reward_id": reward_id, "error_type": type(exc).__name__},
            )
    return expired


@transaction.atomic
def _expire(reward_id: int, card_id: int) -> int:
    card = cards.lock_card(card_id)
    reward = Reward.objects.filter(
        pk=reward_id, card_id=card_id, status=Reward.Status.UNLOCKED
    ).first()
    if card is None or reward is None:
        return 0
    _settle(reward, card, Reward.Status.EXPIRED)
    return 1
