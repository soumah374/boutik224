"""Lectures des annonces (BE-024). Une annonce supprimée n'est jamais renvoyée."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime

from django.db.models import BigIntegerField, F, Q, QuerySet
from django.db.models.fields.json import KeyTextTransform
from django.db.models.functions import Cast
from django.utils import timezone

from apps.core.models import OutboxEvent
from apps.core.periods import Period
from apps.core.selectors import events_between
from apps.shops import services as shop_services

from .models import Listing, ListingPhoto

OWNER_DEFERRED = [f"shop__{name}" for name in shop_services.OWNER_DEFERRED]
PUBLIC_STATES = (Listing.Status.PUBLISHED, Listing.Status.BOOSTED)
# Écrit dans l'outbox à chaque publication aboutie (voir `publishing_shop_ids`).
EVENT_PUBLISHED = "listing.published"


def listings() -> QuerySet[Listing]:
    """Annonces avec leurs relations d'affichage (pas de N+1)."""
    return (
        Listing.objects.filter(deleted_at__isnull=True)
        .select_related("shop__owner", "category", "boost_commune")
        .defer(*OWNER_DEFERRED)
        .prefetch_related("photos")
    )


def get_listing(listing_id: int) -> Listing | None:
    return listings().filter(pk=listing_id).first()


def locked_listing(listing_id: int) -> Listing | None:
    """À appeler dans une transaction : verrouille la seule ligne de l'annonce (`of=self`)."""
    return (
        Listing.objects.select_for_update(of=("self",))
        .select_related("shop__owner")
        .filter(pk=listing_id, deleted_at__isnull=True)
        .first()
    )


def is_public(listing: Listing) -> bool:
    """Publiée ou boostée, dans une vitrine publique. `listing.shop.owner` doit être chargé."""
    return listing.status in PUBLIC_STATES and listing.deleted_at is None and listing.shop.is_public


def public_listings() -> QuerySet[Listing]:
    """Toutes les annonces publiques : la règle de `is_public`, exprimée en requête."""
    return Listing.objects.filter(
        deleted_at__isnull=True,
        status__in=PUBLIC_STATES,
        shop__status=shop_services.STATE_ACTIVE,
        shop__owner__is_active=True,
    )


def public_state_listings(shop_id: int) -> QuerySet[Listing]:
    """Annonces publiées ou boostées d'une vitrine (l'appelant contrôle l'accès à la vitrine)."""
    return listings().filter(shop_id=shop_id, status__in=PUBLIC_STATES)


def count_of_shop(shop_id: int) -> int:
    """Annonces non supprimées, archives comprises (plafond par vitrine)."""
    return Listing.objects.filter(shop_id=shop_id, deleted_at__isnull=True).count()


def listings_of_owner(owner_id: int, status: str | None = None) -> QuerySet[Listing]:
    queryset = listings().filter(shop__owner_id=owner_id)
    return queryset if status is None else queryset.filter(status=status)


def media_ids_in_use(media_ids: Sequence[uuid.UUID]) -> set[uuid.UUID]:
    """Médias référencés par au moins une annonce (pour le nettoyage, BE-021-d)."""
    used = ListingPhoto.objects.filter(media_id__in=media_ids)
    return set(used.values_list("media_id", flat=True))


def listing_ids_using(media_id: uuid.UUID) -> list[int]:
    """Annonces (tous états) qui utilisent ce média, dans l'ordre des verrous."""
    photos = ListingPhoto.objects.filter(media_id=media_id).order_by("listing_id")
    return list(photos.values_list("listing_id", flat=True))


def processing_listings() -> list[tuple[int, datetime]]:
    rows = Listing.objects.filter(status=Listing.Status.PROCESSING, deleted_at__isnull=True)
    return list(rows.order_by("pk").values_list("pk", "status_changed_at"))


def lock_listings(listing_ids: Sequence[int]) -> None:
    """À appeler dans une transaction : verrouille ces annonces, dans l'ordre des identifiants."""
    rows = Listing.objects.select_for_update().filter(pk__in=listing_ids).order_by("pk")
    list(rows.values_list("pk", flat=True))


def lock_listings_of_owner(owner_id: int) -> list[int]:
    """À appeler dans une transaction : verrouille les annonces non supprimées du compte, dans
    l'ordre des identifiants, et les renvoie."""
    rows = Listing.objects.select_for_update(of=("self",)).filter(
        shop__owner_id=owner_id, deleted_at__isnull=True
    )
    return list(rows.order_by("pk").values_list("pk", flat=True))


def media_ids_of(listing_ids: Sequence[int]) -> list[uuid.UUID]:
    photos = ListingPhoto.objects.filter(listing_id__in=listing_ids)
    return list(photos.values_list("media_id", flat=True).distinct().order_by())


# ------------------------------------------------------------- expiration et archivage (BE-025)
def due_to_expire(elapsed: Q) -> QuerySet[Listing]:
    """Publiées ou boostées sans mise à jour depuis leur délai (`elapsed`). Une vitrine masquée
    gèle le délai : son propriétaire ne pourrait pas remettre en vente. Un boost en cours
    repousse l'expiration à sa fin (BE-048)."""
    boosting = Q(boost_paused_at__isnull=False) | Q(boosted_until__gt=timezone.now())
    return Listing.objects.exclude(boosting).filter(
        elapsed,
        status__in=PUBLIC_STATES,
        deleted_at__isnull=True,
        shop__status=shop_services.STATE_ACTIVE,
        shop__owner__anonymized_at__isnull=True,
        shop__owner__is_active=True,
    )


def due_to_archive(elapsed: Q) -> QuerySet[Listing]:
    """Expirées depuis leur délai (`elapsed`). Archiver est définitif : seulement si le
    propriétaire peut encore agir (vitrine active, compte actif)."""
    return Listing.objects.filter(
        elapsed,
        status=Listing.Status.EXPIRED,
        deleted_at__isnull=True,
        shop__status=shop_services.STATE_ACTIVE,
        shop__owner__anonymized_at__isnull=True,
        shop__owner__is_active=True,
    )


def lock_free_rows(due: QuerySet[Listing], size: int) -> list[Listing]:
    """À appeler dans une transaction : au plus `size` annonces de `due`, verrouillées (elles
    seules, `of=self`). Une ligne tenue par une autre écriture est sautée, et les conditions sont
    revérifiées sur la version validée : la tâche n'attend ni n'écrase personne."""
    rows = due.select_for_update(skip_locked=True, of=("self",)).order_by("pk")
    return list(rows[:size])


# ----------------------------------------------------------------------------- boost (BE-048)
def _visible_shop() -> Q:
    return Q(shop__status=shop_services.STATE_ACTIVE, shop__owner__is_active=True)


def _boost_rows() -> QuerySet[Listing]:
    return Listing.objects.filter(deleted_at__isnull=True).select_related("shop__owner")


def boosts_in_commune(commune_id: int) -> QuerySet[Listing]:
    """Annonces de la commune à qui il reste du temps de boost, compteur arrêté compris (vendue,
    suspendue ou vitrine masquée). Ni archivée ni de vitrine fermée : elles ne reviendront pas."""
    remaining = Q(boost_paused_at__isnull=True, boosted_until__gt=timezone.now()) | Q(
        boost_paused_at__isnull=False, boosted_until__gt=F("boost_paused_at")
    )
    return (
        Listing.objects.filter(remaining, boost_commune_id=commune_id, deleted_at__isnull=True)
        .exclude(status=Listing.Status.ARCHIVED)
        .exclude(shop__status=shop_services.STATE_CLOSED)
    )


def boosts_to_pause(now: datetime) -> QuerySet[Listing]:
    """Compteur qui tourne alors que la vitrine est masquée."""
    return _boost_rows().filter(
        ~_visible_shop(),
        status__in=PUBLIC_STATES,
        boost_paused_at__isnull=True,
        boosted_until__gt=now,
    )


def boosts_to_restore(now: datetime) -> QuerySet[Listing]:
    """Annonces de nouveau visibles : compteur arrêté, ou boost en cours non appliqué."""
    paused = Q(boost_paused_at__isnull=False)
    unapplied = Q(status=Listing.Status.PUBLISHED, boosted_until__gt=now)
    return _boost_rows().filter(paused | unapplied, _visible_shop(), status__in=PUBLIC_STATES)


def boosts_to_end(now: datetime) -> QuerySet[Listing]:
    return _boost_rows().filter(
        status=Listing.Status.BOOSTED, boost_paused_at__isnull=True, boosted_until__lte=now
    )


def publishing_shop_ids(period: Period) -> QuerySet[OutboxEvent, int]:
    """Vitrines qui ont publié une annonce pendant la période (sous-requête, BE-066).

    Lu dans les événements « annonce publiée » : `published_at` ne garde que la dernière
    publication, et une annonce vendue, supprimée ou suspendue depuis a bien été publiée.
    """
    events = events_between(EVENT_PUBLISHED, period.start, period.end)
    shop_id = Cast(KeyTextTransform("shop_id", "payload"), BigIntegerField())
    return events.annotate(shop_id=shop_id).values_list("shop_id", flat=True).distinct()
