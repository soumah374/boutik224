"""Crédit des passages (BE-041). Appelé par les consommateurs d'événements, reçus au moins une fois
et sans ordre garanti : seul l'état ACTUEL de la prestation, relu sous verrou, fait foi.

Ordre des verrous : compte du client, prestation, programme, carte.
"""

from django.db import transaction
from django.db.models import F
from django.db.models.functions import Greatest
from django.utils import timezone

from apps.accounts.models import User
from apps.core.outbox import publish_event
from apps.shops import services as shop_services
from apps.trust import services as trust_services

from . import cards, services
from .models import Card, Credit

EVENT_CREDITED = "loyalty.visit_credited"


def _lock_client(visit: trust_services.VisitRef) -> User | None:
    """Compte du client, retrouvé aussi par son numéro : la suppression du compte et le
    rattachement prennent ce verrou en premier."""
    accounts = User.objects.select_for_update(no_key=True)
    if visit.client_id is not None:
        return accounts.filter(pk=visit.client_id).first()
    if visit.phone_hash:
        return accounts.filter(phone_hash=visit.phone_hash).first()
    return None


@transaction.atomic
def credit_visit(transaction_id: int) -> None:
    """Crédite la carte du client une seule fois, et débloque la récompense à l'objectif."""
    seen = trust_services.visit_ref(transaction_id)
    if seen is None:
        return
    account = _lock_client(seen)
    visit = trust_services.visit_ref(transaction_id, lock=True)
    if visit is None or not visit.confirmed:
        return
    if visit.client_id != seen.client_id:
        raise RuntimeError("Compte rattaché entre-temps : à rejouer.")  # repris par le bus
    if Credit.objects.filter(transaction_id=transaction_id).exists():
        return
    shop = shop_services.shop_ref(visit.shop_id)
    if shop is None or shop.status == shop_services.STATE_CLOSED:
        return
    card = _card_for(visit, account)
    if card is None:
        return
    amount = card.version.points_per_visit
    credit = Credit.objects.create(card=card, transaction_id=transaction_id, amount=amount)
    card.balance += amount
    card.save(update_fields=["balance"])
    cards.unlock_reward(card)
    publish_event(EVENT_CREDITED, {"version": 1, "credit_id": credit.pk})


def _card_for(visit: trust_services.VisitRef, account: User | None) -> Card | None:
    if visit.client_id is not None:
        if account is None or account.is_anonymized:
            return None
        if account.is_phone_verified:
            cards.adopt_phone_cards(account.pk, account.phone_hash, shop_id=visit.shop_id)
        found = services.open_card(visit.shop_id, client_id=visit.client_id)
    elif visit.phone_hash:
        found = services.open_card(visit.shop_id, phone_hash=visit.phone_hash)
    else:  # empreinte effacée : compte supprimé, ou doublon du jour
        return None
    if found is None:
        return None
    card = cards.lock_card(found.pk)
    if card is None:
        raise RuntimeError("Carte supprimée entre-temps : à rejouer.")  # repris par le bus
    return card


@transaction.atomic
def withdraw_visit(transaction_id: int) -> None:
    """Prestation annulée : retire son crédit, et la récompense si l'objectif n'est plus atteint."""
    credit = Credit.objects.filter(transaction_id=transaction_id, withdrawn_at=None).first()
    if credit is None:
        return
    card = cards.lock_card(credit.card_id)
    # Relu sous le verrou de la carte : une fusion a pu déplacer le crédit, un rejeu le retirer.
    current = Credit.objects.filter(pk=credit.pk, card=card, withdrawn_at=None).first()
    if card is None or current is None:
        if Credit.objects.filter(pk=credit.pk, withdrawn_at=None).exists():
            raise RuntimeError("Carte fusionnée entre-temps : à rejouer.")  # repris par le bus
        return
    current.withdrawn_at = timezone.now()
    current.save(update_fields=["withdrawn_at"])
    Card.objects.filter(pk=card.pk).update(balance=Greatest(F("balance") - current.amount, 0))
    card.refresh_from_db(fields=["balance"])
    cards.cancel_unearned_reward(card)
    cards.unlock_reward(card)  # une récompense trop chère, venue d'une fusion, a pu céder sa place


@transaction.atomic
def link_client(transaction_id: int) -> None:
    """Un compte vient d'être rattaché à cette prestation : il reprend la carte de son numéro."""
    visit = trust_services.visit_ref(transaction_id)
    if visit is None or visit.client_id is None:
        return
    account = _lock_client(visit)
    if account is None or account.is_anonymized or not account.is_phone_verified:
        return
    for card in cards.adopt_phone_cards(account.pk, account.phone_hash, shop_id=visit.shop_id):
        cards.unlock_reward(card)
