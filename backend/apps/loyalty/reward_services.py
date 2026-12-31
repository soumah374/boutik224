"""Utilisation et expiration des récompenses, cartes inactives (BE-042).

Utilisée ou expirée, une récompense emporte son coût, et lui seul : les passages en plus restent
(décision du 2026-12-30). Ordre des verrous : compte du professionnel, carte, récompense.
"""

import logging
from collections.abc import Callable, Iterable

from django.db import transaction
from django.db.models import Exists, F, OuterRef, Q, QuerySet, Subquery
from django.db.models.functions import Greatest
from django.utils import timezone

from apps.accounts.models import User
from apps.core import parameters
from apps.core.outbox import publish_event

from . import cards, services
from .errors import RewardNotFoundError, RewardUnavailableError
from .models import Card, Credit, Reward

logger = logging.getLogger(__name__)

EVENT_USED = "loyalty.reward_used"
EVENT_VERSION = 1
BATCH = 500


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
    validity = parameters.schedule(parameters.REWARD_VALIDITY)
    rows = Reward.objects.filter(
        validity.running("unlocked_at", timezone.now()),
        card__shop_id=shop_id,
        status=Reward.Status.UNLOCKED,
    )
    if transaction_id is not None:
        rows = rows.filter(card__credits__transaction_id=transaction_id)
    return rows.select_related("version").annotate(last_visit_at=Subquery(last_visit))


def _lock_reward(shop_id: int, reward_id: int) -> tuple[Card, Reward]:
    """Carte verrouillée et sa récompense, relue ensuite. Une fusion simultanée peut déplacer la
    récompense une fois : la carte du compte, elle, ne disparaît plus."""
    rows = Reward.objects.filter(pk=reward_id, card__shop_id=shop_id)
    for _ in range(2):
        card_id = rows.values_list("card_id", flat=True).first()
        card = None if card_id is None else cards.lock_card(card_id)
        reward = None if card is None else rows.filter(card=card).first()
        if card is not None and reward is not None:
            return card, reward
    raise RewardNotFoundError()


@transaction.atomic
def use_reward(actor: User, shop_id: int, reward_id: int) -> Reward:
    """Le professionnel remet la récompense : une seule fois, avant son échéance."""
    services.lock_managed_shop(actor, shop_id)
    card, reward = _lock_reward(shop_id, reward_id)
    validity = parameters.schedule(parameters.REWARD_VALIDITY)
    if reward.status != Reward.Status.UNLOCKED or reward.expires_at(validity) <= timezone.now():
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


def _each(rows: Iterable[int], settle: Callable[[int], int], failure: str) -> int:
    """Une carte en échec n'arrête pas les autres ; elle est reprise au passage suivant."""
    settled = 0
    for pk in rows:
        try:
            settled += settle(pk)
        except Exception as exc:
            logger.error(failure, extra={"object_id": pk, "error_type": type(exc).__name__})
    return settled


def expire_rewards() -> int:
    """Passage périodique : récompenses dont la validité est passée."""
    validity = parameters.schedule(parameters.REWARD_VALIDITY)
    due = Reward.objects.filter(
        validity.elapsed("unlocked_at", timezone.now()), status=Reward.Status.UNLOCKED
    )
    ids = list(due.order_by("unlocked_at").values_list("pk", flat=True)[:BATCH])
    return _each(ids, _expire, "loyalty_reward_expiry_failed")


@transaction.atomic
def _expire(reward_id: int) -> int:
    seen = Reward.objects.filter(pk=reward_id).values_list("card_id", flat=True).first()
    card = None if seen is None else cards.lock_card(seen)
    reward = Reward.objects.filter(pk=reward_id, card=card, status=Reward.Status.UNLOCKED).first()
    if card is None or reward is None:
        return 0
    _settle(reward, card, Reward.Status.EXPIRED)
    return 1


# --------------------------------------------------------------------------- cartes inactives
def _inactive_cards() -> QuerySet[Card]:
    """Aucun passage crédité qui protège encore la carte (chacun vaut la durée en vigueur à sa
    date : 12 mois par défaut), ni récompense encore valable."""
    inactivity = parameters.schedule(parameters.CARD_INACTIVITY)
    now = timezone.now()
    recent = Credit.objects.filter(inactivity.running("created_at", now), card=OuterRef("pk"))
    due = Reward.objects.filter(card=OuterRef("pk"), status=Reward.Status.UNLOCKED)
    return Card.objects.filter(
        inactivity.elapsed("created_at", now),
        ~Exists(recent),
        ~Exists(due),
        Q(balance__gt=0) | Q(client__isnull=True),
    )


def close_inactive_cards() -> int:
    """Passage périodique : tampons perdus (décision du 2026-12-30). La carte d'un client sans
    compte disparaît, et avec elle l'empreinte de son numéro."""
    ids = list(_inactive_cards().order_by("pk").values_list("pk", flat=True)[:BATCH])
    return _each(ids, _close_card, "loyalty_card_closing_failed")


@transaction.atomic
def _close_card(card_id: int) -> int:
    card = cards.lock_card(card_id)
    if card is None or not _inactive_cards().filter(pk=card_id).exists():
        return 0  # un passage vient d'être crédité
    if card.client_id is None:
        card.rewards.all().delete()
        card.credits.all().delete()
        card.delete()
    else:
        card.balance = 0
        card.save(update_fields=["balance"])
    return 1
