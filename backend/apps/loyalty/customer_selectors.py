"""Fichier clients d'un professionnel (BE-044) : les cartes de SA vitrine, rien d'autre."""

from datetime import timedelta

from django.db.models import Exists, OuterRef, Q, QuerySet, Subquery
from django.utils import timezone

from apps.accounts.models import User
from apps.core import parameters

from . import services
from .models import Card, Credit, Reward


def customers(
    actor: User,
    shop_id: int,
    *,
    q: str = "",
    has_reward: bool | None = None,
    not_seen_days: int | None = None,
) -> QuerySet[Card]:
    """Clients de la vitrine de `actor` : au moins un passage non annulé, compte non supprimé.

    La recherche porte sur le nom seulement, et jamais sur des chiffres : un numéro écrit dans le
    nom, masqué à l'affichage, ne se devine pas par essais.
    """
    services.check_managed_shop(actor, shop_id)
    last_visit = (
        Credit.objects.filter(card=OuterRef("pk"), withdrawn_at=None)
        .order_by("-transaction__confirmed_at")
        .values("transaction__confirmed_at")[:1]
    )
    validity = parameters.schedule(parameters.REWARD_VALIDITY)
    reward = Reward.objects.filter(
        validity.running("unlocked_at", timezone.now()),
        card=OuterRef("pk"),
        status=Reward.Status.UNLOCKED,
    )
    rows = (
        Card.objects.filter(shop_id=shop_id)
        .filter(Q(client__isnull=True) | Q(client__anonymized_at__isnull=True))
        .select_related("client", "version__program")
        .annotate(last_visit_at=Subquery(last_visit), has_reward=Exists(reward))
        .filter(last_visit_at__isnull=False)
    )
    if any(character.isdigit() for character in q):
        return rows.none()
    if q:
        rows = rows.filter(client__full_name__icontains=q)
    if has_reward is not None:
        rows = rows.filter(has_reward=has_reward)
    if not_seen_days is not None:
        rows = rows.filter(last_visit_at__lt=timezone.now() - timedelta(days=not_seen_days))
    return rows
