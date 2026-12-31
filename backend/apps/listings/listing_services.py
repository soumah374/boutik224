"""Logique métier des annonces (BE-024). Les vues n'écrivent que par ce module."""

from __future__ import annotations

import logging
import unicodedata
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import redis
from django.conf import settings
from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone

from apps.accounts.models import User
from apps.core.exceptions import RateLimitedError
from apps.core.log_filters import mask_phone_numbers
from apps.core.outbox import publish_event
from apps.core.public_text import clean_public_paragraphs, clean_public_text
from apps.core.rate_limit import hit
from apps.shops import services as shop_services

from . import boost_services
from . import listing_selectors as selectors
from . import services as media_services
from .errors import (
    InvalidListingError,
    ListingAccountDeletedError,
    ListingHiddenError,
    ListingLimitError,
    ListingMediaFailedError,
    ListingMediaNotReadyError,
    ListingMediaUnknownError,
    ListingNotBoostableError,
    ListingNotModifiableError,
    ListingNotProfessionalError,
    ListingPhotoLimitError,
    ListingSuspendedError,
    NotListingOwnerError,
    ShopClosedError,
    ShopNotActiveError,
    ShopRequiredError,
)
from .models import (
    DESCRIPTION_MAX_LENGTH,
    MAX_LISTING_PHOTOS,
    TITLE_MAX_LENGTH,
    Actor,
    Listing,
    ListingPhoto,
)

logger = logging.getLogger(__name__)

EVENT_PUBLISHED = selectors.EVENT_PUBLISHED
EVENT_VERSION = 1
DAY_SECONDS = 86_400
# Demander la publication d'une annonce déjà là est sans effet (rejeu sur réseau instable).
ALREADY_PUBLISHING = frozenset(
    {Listing.Status.PROCESSING, Listing.Status.PUBLISHED, Listing.Status.BOOSTED}
)

EDITABLE_FIELDS = ("title", "description", "price", "category", "stock")
# États visibles (ou rétablissables sans repasser par le traitement) : photos prêtes exigées.
READY_PHOTOS_ONLY = frozenset(
    {Listing.Status.PUBLISHED, Listing.Status.BOOSTED, Listing.Status.SUSPENDED}
)


def _clean_title(title: str) -> str:
    cleaned = mask_phone_numbers(clean_public_text(title))[:TITLE_MAX_LENGTH].strip()
    # Lettre, chiffre, ponctuation ou symbole : ni accent seul, ni variante, ni usage privé.
    if not any(unicodedata.category(char)[0] in "LNPS" for char in cleaned):
        raise InvalidListingError(details={"title": ["Ce champ ne peut être vide."]})
    return cleaned


def _clean_texts(fields: dict[str, Any]) -> None:
    if "title" in fields:
        fields["title"] = _clean_title(fields["title"])
    if "description" in fields:
        fields["description"] = clean_public_paragraphs(
            fields["description"], DESCRIPTION_MAX_LENGTH
        )


def _check_coherence(listing: Listing) -> None:
    """Règles qui lient les champs selon le type (produit ou service)."""
    errors: dict[str, list[str]] = {}
    if listing.kind == Listing.Kind.PRODUCT:
        if listing.price is None:
            errors["price"] = ["Obligatoire pour un produit."]
        if listing.category_id is None:
            errors["category"] = ["Obligatoire pour un produit."]
    elif listing.stock is not None:
        errors["stock"] = ["Un service n'a pas de stock."]
    if errors:
        raise InvalidListingError(details=errors)


def _require_professional(actor: User) -> None:
    if actor.role != User.Role.PRO:
        raise ListingNotProfessionalError()


def _lock_live_account(user: User) -> None:
    """Comme pour la vitrine : attend une suppression de compte en cours, qui ne pourrait pas
    effacer une annonce insérée après son passage."""
    live = User.objects.select_for_update().filter(pk=user.pk, anonymized_at__isnull=True)
    if live.first() is None:
        raise ListingAccountDeletedError()


def ensure_can_manage(actor: User, listing: Listing) -> None:
    """Propriétaire seul. Un tiers n'apprend rien d'une annonce qui n'est pas publique."""
    if listing.shop.owner_id != actor.pk:
        if not selectors.is_public(listing):
            raise ListingHiddenError()
        raise NotListingOwnerError()


def check_boostable(owner_id: int, listing_id: int) -> None:
    """Service public (paiements) : l'annonce appartient à `owner_id` et peut être boostée.
    Celle d'un autre compte est introuvable."""
    listing = selectors.get_listing(listing_id)
    if listing is None or listing.shop.owner_id != owner_id:
        raise ListingHiddenError()
    if not selectors.is_public(listing):
        raise ListingNotBoostableError(details={"status": str(listing.status)})


def _lock(listing_id: int) -> Listing:
    """Verrou de la ligne annonce seule ; une annonce supprimée entre-temps n'existe plus."""
    listing = selectors.locked_listing(listing_id)
    if listing is None:
        raise ListingHiddenError()
    return listing


def _lock_own(actor: User, listing_id: int) -> Listing:
    listing = _lock(listing_id)
    ensure_can_manage(actor, listing)
    return listing


def _set_photos(listing: Listing, owner: User, media_ids: Sequence[uuid.UUID]) -> None:
    """Remplace les photos par `media_ids`, dans cet ordre (tout ou rien).

    À appeler avec la ligne de l'annonce verrouillée (ou juste créée).
    """
    if len(media_ids) > MAX_LISTING_PHOTOS:
        raise ListingPhotoLimitError(details={"max": MAX_LISTING_PHOTOS})
    if len(set(media_ids)) != len(media_ids):
        raise InvalidListingError(details={"photos": ["Chaque photo une seule fois."]})
    states = media_services.media_states(media_ids, owner_id=owner.pk, lock=True)
    for media_id in media_ids:
        state = states.get(media_id)
        if state is None:
            raise ListingMediaUnknownError()
        if state == media_services.STATE_FAILED:
            raise ListingMediaFailedError()
        too_early = state == media_services.STATE_PENDING or (
            listing.status in READY_PHOTOS_ONLY and state != media_services.STATE_READY
        )
        if too_early:
            raise ListingMediaNotReadyError(details={"status": state})
    listing.photos.all().delete()
    ListingPhoto.objects.bulk_create(
        ListingPhoto(listing=listing, media_id=media_id, position=position)
        for position, media_id in enumerate(media_ids)
    )
    media_services.mark_used(media_ids)


@transaction.atomic
def create_listing(
    owner: User,
    *,
    kind: str,
    title: str,
    photos: Sequence[uuid.UUID] = (),
    **fields: Any,
) -> Listing:
    """Crée un brouillon dans la vitrine du professionnel."""
    _require_professional(owner)
    _lock_live_account(owner)
    shop = shop_services.owner_shop(owner.pk)
    if shop is None:
        raise ShopRequiredError()
    if shop.status == shop_services.STATE_CLOSED:
        raise ShopClosedError()
    # Le verrou du compte sérialise les créations : le plafond tient sous concurrence.
    maximum = int(settings.LISTING_MAX_PER_SHOP)
    if selectors.count_of_shop(shop.id) >= maximum:
        raise ListingLimitError(details={"max": maximum})
    fields["title"] = title
    _clean_texts(fields)
    listing = Listing(shop_id=shop.id, kind=kind, **fields)
    _check_coherence(listing)
    listing.save()
    _set_photos(listing, owner, photos)
    return listing


@transaction.atomic
def update_listing(actor: User, listing_id: int, **changes: Any) -> Listing:
    """Modification partielle des champs fournis."""
    listing = _lock_own(actor, listing_id)
    _require_professional(actor)
    if listing.status == Listing.Status.ARCHIVED:
        raise ListingNotModifiableError()
    if listing.status == Listing.Status.SUSPENDED:
        raise ListingSuspendedError()
    _clean_texts(changes)
    for name in EDITABLE_FIELDS:
        if name in changes:
            setattr(listing, name, changes[name])
    _check_coherence(listing)
    fields = [n for n in EDITABLE_FIELDS if n in changes]
    if changes:  # une requête vide ne repousse pas l'expiration
        listing.refreshed_at = timezone.now()
        fields.append("refreshed_at")
    listing.save(update_fields=[*fields, "updated_at"])
    if "photos" in changes:
        _set_photos(listing, actor, changes["photos"])
        if listing.status == Listing.Status.PROCESSING:
            _settle(listing)
    return listing


# ------------------------------------------------------------- publication (Séquence 3.2)
def _record_publication_error(listing: Listing, error: str) -> None:
    listing.publication_error = error
    listing.save(update_fields=["publication_error", "updated_at"])


def _abort_publication(listing: Listing, error: str) -> None:
    listing.transition_to(Listing.Status.DRAFT, Actor.SYSTEM)
    _record_publication_error(listing, error)


def _publication_obstacle(listing: Listing) -> str:
    """Conditions de la demande, revérifiées à la fin du traitement : vitrine active et compte
    professionnel. Vide si rien ne s'oppose à la publication."""
    shop = shop_services.shop_ref(listing.shop_id)
    if shop is None or shop.status != shop_services.STATE_ACTIVE:
        return Listing.PublicationError.SHOP_NOT_ACTIVE
    owner = User.objects.filter(pk=shop.owner_id, role=User.Role.PRO, anonymized_at__isnull=True)
    return "" if owner.exists() else Listing.PublicationError.NOT_PROFESSIONAL


def _settle(listing: Listing) -> None:
    """Conclut le traitement d'après l'état ACTUEL des photos (l'ordre des messages est sans
    importance). `listing` : verrouillée et « en traitement ». Les médias sont verrouillés."""
    media_ids = [photo.media_id for photo in listing.photos.all()]
    states = media_services.media_states(media_ids, lock=True)
    found = [states.get(media_id) for media_id in media_ids]
    if any(state is None or state == media_services.STATE_FAILED for state in found):
        _abort_publication(listing, Listing.PublicationError.MEDIA_FAILED)
    elif all(state == media_services.STATE_READY for state in found):
        obstacle = _publication_obstacle(listing)
        if obstacle:
            _abort_publication(listing, obstacle)
            return
        listing.transition_to(Listing.Status.PUBLISHED, Actor.SYSTEM)
        boost_services.restore(listing)  # remise en vente avant la fin du boost
        publish_event(
            EVENT_PUBLISHED,
            {"version": EVENT_VERSION, "listing_id": listing.pk, "shop_id": listing.shop_id},
        )


def _enforce_publish_quota(shop_id: int) -> None:
    """Publications par jour et par vitrine : vendre et republier en boucle ne remonte pas une
    annonce sans fin. Ouvert si Redis est indisponible."""
    try:
        result = hit(
            f"listings:publish:quota:shop:{shop_id}",
            limit=int(settings.LISTING_PUBLISH_DAILY_LIMIT),
            window_seconds=DAY_SECONDS,
        )
    except redis.RedisError:
        logger.error("listing_publish_quota_unavailable")
        return
    if not result.allowed:
        raise RateLimitedError(retry_after=result.retry_after)


@transaction.atomic
def publish_listing(actor: User, listing_id: int) -> Listing:
    """Demande de publication : « en traitement », puis publiée dès que les photos sont prêtes
    (immédiatement si rien n'est à attendre)."""
    listing = _lock_own(actor, listing_id)
    _require_professional(actor)
    if listing.status in ALREADY_PUBLISHING:
        return listing
    listing.transition_to(Listing.Status.PROCESSING, Actor.OWNER)
    shop = shop_services.owner_shop(actor.pk)
    if shop is None or shop.status != shop_services.STATE_ACTIVE:
        raise ShopNotActiveError(details={"status": None if shop is None else shop.status})
    _enforce_publish_quota(shop.id)  # en dernier : une demande refusée ne compte pas
    _record_publication_error(listing, Listing.PublicationError.NONE)
    _settle(listing)
    return listing


@transaction.atomic
def settle_listing(listing_id: int) -> None:
    """Réévalue une annonce « en traitement » ; sans effet dans tout autre état (rejouable)."""
    listing = selectors.locked_listing(listing_id)
    if listing is not None and listing.status == Listing.Status.PROCESSING:
        _settle(listing)


@transaction.atomic
def on_media_settled(media_id: uuid.UUID) -> None:
    """Un média est prêt ou refusé. Les annonces qui l'utilisent sont verrouillées quel que soit
    leur état : une publication en cours de validation est ainsi attendue, pas manquée. Toutes
    le sont avant le premier média, et tous leurs médias en une fois (même ordre partout : pas
    d'interblocage)."""
    listing_ids = selectors.listing_ids_using(media_id)
    selectors.lock_listings(listing_ids)
    media_services.media_states(selectors.media_ids_of(listing_ids), lock=True)
    for listing_id in listing_ids:
        settle_listing(listing_id)


def resume_processing_listings() -> None:
    """Filet périodique : message perdu (on conclut) ou traitement sans fin (retour en
    brouillon après `LISTING_PROCESSING_TIMEOUT_HOURS`). Un échec n'arrête pas le reste."""
    limit = timezone.now() - timedelta(hours=int(settings.LISTING_PROCESSING_TIMEOUT_HOURS))
    for listing_id, since in selectors.processing_listings():
        try:
            settle_listing(listing_id)
            if since < limit:
                _time_out(listing_id)
        except Exception as error:
            # Identifiant et type seuls : le message d'erreur peut contenir des données.
            logger.error(
                "listing_resume_failed listing=%s error=%s", listing_id, type(error).__name__
            )


@transaction.atomic
def _time_out(listing_id: int) -> None:
    listing = selectors.locked_listing(listing_id)
    if listing is not None and listing.status == Listing.Status.PROCESSING:
        _abort_publication(listing, Listing.PublicationError.MEDIA_TIMEOUT)


# ------------------------------------------------------- actions du propriétaire et du staff
def _move_own(actor: User, listing_id: int, target: str) -> Listing:
    """Change l'état à la demande du propriétaire. Déjà dans cet état : sans effet (rejeu).

    Sans condition de rôle : retirer son contenu reste toujours possible.
    """
    listing = _lock_own(actor, listing_id)
    if listing.status != target:
        listing.transition_to(target, Actor.OWNER)
        if target == Listing.Status.SOLD:
            boost_services.unpause(listing)  # perdu sauf remise en vente avant la date de fin
        elif target == Listing.Status.ARCHIVED:
            boost_services.forfeit(listing)
    return listing


@transaction.atomic
def mark_sold(actor: User, listing_id: int) -> Listing:
    return _move_own(actor, listing_id, Listing.Status.SOLD)


@transaction.atomic
def cancel_publication(actor: User, listing_id: int) -> Listing:
    """Abandonne une publication en attente de ses photos : retour en brouillon."""
    return _move_own(actor, listing_id, Listing.Status.DRAFT)


@transaction.atomic
def archive_listing(actor: User, listing_id: int) -> Listing:
    """Une annonce suspendue ne s'archive pas : son propriétaire peut seulement la supprimer."""
    if _lock_own(actor, listing_id).status == Listing.Status.SUSPENDED:
        raise ListingSuspendedError()
    return _move_own(actor, listing_id, Listing.Status.ARCHIVED)


def _erase(listing_ids: Sequence[int], actor: str) -> None:
    """Retire définitivement : archivées, texte et photos effacés. La ligne (et son prix) reste.

    Nombre de requêtes indépendant du nombre d'annonces.
    """
    Listing.erase_many(listing_ids, actor)
    ListingPhoto.objects.filter(listing_id__in=listing_ids).delete()


@transaction.atomic
def delete_listing(actor: User, listing_id: int) -> None:
    _erase([_lock_own(actor, listing_id).pk], Actor.OWNER)


@transaction.atomic
def pause_owner_boosts(owner_id: int) -> None:
    """Service public (comptes) : arrête à l'instant le compteur des boosts d'un compte suspendu
    (BE-048 : le temps est rendu). Le balayage les relance après la réactivation."""
    selectors.lock_listings_of_owner(owner_id)
    visible = selectors.listings_of_owner(owner_id).filter(
        status__in=selectors.PUBLIC_STATES, deleted_at__isnull=True
    )
    for listing in visible:
        boost_services.pause(listing)


@transaction.atomic
def suspend_listing(listing_id: int) -> Listing:
    """Décision de modération (backoffice, BE-063) : publiée ou boostée -> suspendue."""
    listing = _lock(listing_id)
    listing.transition_to(Listing.Status.SUSPENDED, Actor.STAFF)
    boost_services.pause(listing)
    return listing


@transaction.atomic
def reinstate_listing(listing_id: int) -> Listing:
    """Levée de suspension : suspendue -> publiée."""
    listing = _lock(listing_id)
    listing.transition_to(Listing.Status.PUBLISHED, Actor.STAFF)
    boost_services.restore(listing)
    return listing


# ------------------------------------------------------------------ suppression du compte
@transaction.atomic
def erase_owner_listings(user_id: int) -> None:
    """Efface toutes les annonces d'un compte supprimé, en bloc. Rejouable."""
    listing_ids = selectors.lock_listings_of_owner(user_id)
    if listing_ids:
        _erase(listing_ids, Actor.SYSTEM)


# --------------------------------------------------- lectures pour les autres modules (BE-030)
KIND_CHOICES = Listing.Kind.choices


@dataclass(frozen=True)
class ListingCard:
    """Ce qu'un autre module affiche d'une annonce publique."""

    id: int
    shop_id: int
    kind: str
    title: str
    price: int | None
    category: tuple[str, str] | None  # code, nom
    published_at: datetime | None
    images: dict[str, media_services.PublicImage]  # première photo prête, vide sinon


def public_listings() -> QuerySet[Listing]:
    """Annonces visibles de tous, à filtrer et trier par l'appelant."""
    return selectors.public_listings()


@dataclass(frozen=True)
class ModeratedListing:
    id: int
    shop_id: int
    owner_id: int
    status: str
    title: str
    description: str
    images: dict[str, media_services.PublicImage]


def moderated_listings(listing_ids: Sequence[int]) -> list[ModeratedListing]:
    """Annonces déjà publiées et non supprimées, telles que la modération les voit. Un brouillon
    jamais publié n'est pas montré."""
    rows = list(
        Listing.objects.filter(
            pk__in=listing_ids, published_at__isnull=False, deleted_at__isnull=True
        )
        .select_related("shop")
        .prefetch_related("photos")
        .defer("search_vector")
    )
    images = _first_images(rows)
    return [
        ModeratedListing(
            id=row.pk,
            shop_id=row.shop_id,
            owner_id=row.shop.owner_id,
            status=row.status,
            title=row.title,
            description=row.description,
            images=images[row.pk],
        )
        for row in rows
    ]


def _first_images(rows: Sequence[Listing]) -> dict[int, dict[str, media_services.PublicImage]]:
    """Première photo prête de chaque annonce (`photos` déjà chargées), vide sinon."""
    media_ids = [photo.media_id for row in rows for photo in row.photos.all()]
    images = media_services.public_images(media_ids)
    return {
        row.pk: next((images[p.media_id] for p in row.photos.all() if p.media_id in images), {})
        for row in rows
    }


def public_cards(listing_ids: Sequence[int]) -> dict[int, ListingCard]:
    """Cartes des annonces encore publiques parmi `listing_ids`, en trois requêtes."""
    rows = list(
        selectors.public_listings()
        .filter(pk__in=listing_ids)
        .select_related("category")
        .prefetch_related("photos")
        .defer("search_vector")
    )
    images = _first_images(rows)
    return {
        row.pk: ListingCard(
            id=row.pk,
            shop_id=row.shop_id,
            kind=row.kind,
            title=row.title,
            price=row.price,
            category=None if row.category is None else (row.category.code, row.category.name),
            published_at=row.published_at,
            images=images[row.pk],
        )
        for row in rows
    }
