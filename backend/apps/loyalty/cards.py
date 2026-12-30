"""Solde, récompense et fusion des cartes. À appeler dans une transaction."""

from math import ceil

from django.db.models import QuerySet
from django.utils import timezone

from apps.core.outbox import publish_event

from .models import Card, Reward

EVENT_UNLOCKED = "loyalty.reward_unlocked"
EVENT_VERSION = 1


def lock_card(card_id: int) -> Card | None:
    cards = Card.objects.select_for_update(of=("self",)).select_related("version")
    return cards.filter(pk=card_id).first()


def _unlocked(card: Card) -> QuerySet[Reward]:
    return Reward.objects.filter(card=card, status=Reward.Status.UNLOCKED)


def unlock_reward(card: Card) -> None:
    """À l'objectif, débloque et annonce une récompense, une seule à la fois. La carte est
    verrouillée par l'appelant."""
    goal = card.version.goal
    if card.balance < goal or _unlocked(card).exists():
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
    """Après un retrait : annule la récompense que le solde ne couvre plus."""
    _cancel(_unlocked(card).filter(cost__gt=card.balance))


def _cancel(rewards: QuerySet[Reward]) -> None:
    rewards.update(status=Reward.Status.CANCELLED, cancelled_at=timezone.now())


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
    (tampons et points ne s'additionnent pas). Une récompense débloquée reste due, à son coût en
    passages ; si les deux cartes en ont une, celle du compte est gardée."""
    per_visit = target.version.points_per_visit
    source_per_visit = source.version.points_per_visit
    target.balance += source.balance // source_per_visit * per_visit
    target.save(update_fields=["balance"])
    source.credits.update(card=target, amount=per_visit)
    if _unlocked(target).exists():
        _cancel(_unlocked(source))
    for reward in source.rewards.all():
        reward.card = target
        reward.cost = ceil(reward.cost / source_per_visit) * per_visit
        reward.save(update_fields=["card", "cost"])
    source.delete()
