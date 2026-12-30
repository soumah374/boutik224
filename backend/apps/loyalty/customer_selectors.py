"""Fichier clients d'un professionnel (BE-044) : les cartes de SA vitrine, rien d'autre."""

from datetime import timedelta

from django.db.models import Exists, F, OuterRef, Q, QuerySet, Subquery
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.accounts.models import User

from . import services
from .models import REWARD_VALIDITY, Card, Credit, Reward


def customers(
    actor: User,
    shop_id: int,
    *,
    q: str = "",
    has_reward: bool | None = None,
    not_seen_days: int | None = None,
) -> QuerySet[Card]:
    """Cartes des clients de la vitrine de `actor`, comptes supprimés exclus.

    `seen_at` sert au tri et aux filtres : dernier passage non annulé, sinon ouverture de la carte.
    La recherche porte sur le nom seulement : un numéro ne se devine pas par essais.
    """
    services.check_managed_shop(actor, shop_id)
    last_visit = (
        Credit.objects.filter(card=OuterRef("pk"), withdrawn_at=None)
        .order_by("-transaction__confirmed_at")
        .values("transaction__confirmed_at")[:1]
    )
    reward = Reward.objects.filter(
        card=OuterRef("pk"),
        status=Reward.Status.UNLOCKED,
        unlocked_at__gt=timezone.now() - REWARD_VALIDITY,
    )
    rows = (
        Card.objects.filter(shop_id=shop_id)
        .filter(Q(client__isnull=True) | Q(client__anonymized_at__isnull=True))
        .select_related("client", "version__program")
        .annotate(last_visit_at=Subquery(last_visit), has_reward=Exists(reward))
        .annotate(seen_at=Coalesce(F("last_visit_at"), F("created_at")))
    )
    if q:
        rows = rows.filter(client__full_name__icontains=q)
    if has_reward is not None:
        rows = rows.filter(has_reward=has_reward)
    if not_seen_days is not None:
        rows = rows.filter(seen_at__lt=timezone.now() - timedelta(days=not_seen_days))
    return rows
