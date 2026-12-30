"""Solde, récompense et fusion des cartes. À appeler dans une transaction."""

from django.utils import timezone

from apps.core.outbox import publish_event

from .models import Card, Reward

EVENT_UNLOCKED = "loyalty.reward_unlocked"
EVENT_VERSION = 1


def lock_card(card_id: int) -> Card | None:
    cards = Card.objects.select_for_update(of=("self",)).select_related("version")
    return cards.filter(pk=card_id).first()


def refresh_reward(card: Card) -> None:
    """Accorde la récompense au solde : débloquée et annoncée à l'objectif, annulée en dessous.
    Une seule à la fois ; la carte est verrouillée par l'appelant."""
    unlocked = Reward.objects.filter(card=card, status=Reward.Status.UNLOCKED)
    if card.balance < card.version.goal:
        _cancel(card)
        return
    if unlocked.exists():
        return
    reward = Reward.objects.create(card=card, version=card.version)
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


def _cancel(card: Card) -> None:
    Reward.objects.filter(card=card, status=Reward.Status.UNLOCKED).update(
        status=Reward.Status.CANCELLED, cancelled_at=timezone.now()
    )


def adopt_phone_cards(user_id: int, phone_hash: str, *, shop_id: int | None = None) -> list[Card]:
    """Rattache au compte les cartes ouvertes avec son numéro ; fusionne avec la sienne s'il en a
    déjà une dans la vitrine. L'appelant verrouille le compte. Renvoie les cartes modifiées, dont
    la récompense reste à accorder au solde."""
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
    (tampons et points ne s'additionnent pas)."""
    per_visit = target.version.points_per_visit
    target.balance += source.balance // source.version.points_per_visit * per_visit
    target.save(update_fields=["balance"])
    source.credits.update(card=target, amount=per_visit)
    _cancel(source)
    source.rewards.update(card=target)
    source.delete()
