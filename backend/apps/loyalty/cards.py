"""Solde, récompense et fusion des cartes. À appeler dans une transaction."""

from math import ceil

from django.db.models import QuerySet
from django.utils import timezone

from apps.accounts.models import User
from apps.core.outbox import publish_event
from apps.shops import services as shop_services

from .models import Card, Reward

EVENT_UNLOCKED = "loyalty.reward_unlocked"
EVENT_VERSION = 1


def lock_card(card_id: int) -> Card | None:
    cards = Card.objects.select_for_update(of=("self",)).select_related("version")
    return cards.filter(pk=card_id).first()


def _unlocked(card: Card) -> QuerySet[Reward]:
    return Reward.objects.filter(card=card, status=Reward.Status.UNLOCKED)


def unlock_reward(card: Card) -> None:
    """À l'objectif, débloque et annonce une récompense, une seule à la fois ; jamais pour un
    compte supprimé ni dans une vitrine fermée. La carte est verrouillée par l'appelant."""
    goal = card.version.goal
    if card.balance < goal or _unlocked(card).exists():
        return
    deleted = User.objects.filter(anonymized_at__isnull=False)
    if card.client_id is not None and deleted.filter(pk=card.client_id).exists():
        return
    shop = shop_services.shop_ref(card.shop_id)
    if shop is None or shop.status == shop_services.STATE_CLOSED:
        return
    reward = Reward.objects.create(card=card, version=card.version, cost=goal)
    publish_event(
        EVENT_UNLOCKED,
        {
            "version": EVENT_VERSION,
            "reward_id": reward.pk,
            "card_id": card.pk,
            "shop_id": card.shop_id,
            "client_id": card.client_id,
        },
    )


def cancel_unearned_reward(card: Card) -> None:
    """Après un retrait : annule les récompenses que le solde ne couvre plus, la plus chère
    d'abord, pour en garder le plus possible."""
    covered = 0
    for reward in _unlocked(card).order_by("cost", "pk"):
        if covered + reward.cost <= card.balance:
            covered += reward.cost
            continue
        reward.status, reward.cancelled_at = Reward.Status.CANCELLED, timezone.now()
        reward.save(update_fields=["status", "cancelled_at"])


def adopt_phone_cards(user_id: int, phone_hash: str, *, shop_id: int | None = None) -> list[Card]:
    """Rattache au compte les cartes ouvertes avec son numéro ; fusionne avec la sienne s'il en a
    déjà une dans la vitrine. L'appelant verrouille le compte. Renvoie les cartes modifiées, dont
    l'objectif est peut-être atteint."""
    if not phone_hash:
        return []
    found = Card.objects.filter(phone_hash=phone_hash)
    if shop_id is not None:
        found = found.filter(shop_id=shop_id)
    adopted = []
    for card_id in list(found.order_by("pk").values_list("pk", flat=True)):
        source = lock_card(card_id)
        if source is None:
            continue
        own = Card.objects.filter(shop_id=source.shop_id, client_id=user_id).first()
        target = None if own is None else lock_card(own.pk)
        if target is None:
            source.client_id, source.phone_hash = user_id, ""
            source.save(update_fields=["client", "phone_hash"])
            adopted.append(source)
        else:
            _merge(source, target)
            adopted.append(target)
    return adopted


def _merge(source: Card, target: Card) -> None:
    """Les conditions du compte s'appliquent : chaque passage repris vaut un passage de sa carte
    (tampons et points ne s'additionnent pas), un reste comptant pour un passage entier. Les
    récompenses débloquées des deux cartes restent dues, toujours couvertes par le solde."""
    per_visit = target.version.points_per_visit
    source_per_visit = source.version.points_per_visit

    def converted(amount: int) -> int:
        if per_visit == source_per_visit:
            return amount
        return ceil(amount / source_per_visit) * per_visit

    due = 0
    for reward in source.rewards.all():
        reward.card, reward.cost = target, converted(reward.cost)
        reward.save(update_fields=["card", "cost"])
        if reward.status == Reward.Status.UNLOCKED:
            due += reward.cost
    target.balance += max(converted(source.balance), due)
    target.save(update_fields=["balance"])
    source.credits.update(card=target, amount=per_visit)
    source.delete()
