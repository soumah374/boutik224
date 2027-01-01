"""Logique métier de la vitrine : création, modification, états, galerie (photos :
`photo_services.py`)."""

from __future__ import annotations

import logging
import uuid
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

import redis
from django.conf import settings
from django.contrib.gis.db.models import PointField
from django.contrib.gis.db.models.functions import Distance
from django.contrib.gis.geos import Point
from django.contrib.postgres.search import SearchQuery
from django.db import IntegrityError, transaction
from django.db.models import F, QuerySet
from django.db.models.functions import Cast
from django.utils import timezone

from apps.accounts import legal_services, professional
from apps.accounts.errors import AccountDisabledError
from apps.accounts.models import User
from apps.core.client_ip import ip_bucket
from apps.core.crypto import blind_index
from apps.core.exceptions import RateLimitedError
from apps.core.log_filters import mask_phone_numbers
from apps.core.outbox import publish_event
from apps.core.public_text import clean_public_paragraphs, clean_public_text
from apps.core.rate_limit import hit
from apps.listings import services as media_services
from apps.referentials.models import Quartier, Trade

from . import qr, selectors
from .errors import (
    AccountDeletedError,
    InvalidOrderError,
    InvalidQrTokenError,
    InvalidShopTransitionError,
    MediaAlreadyUsedError,
    MediaFailedError,
    MediaNotReadyError,
    MediaUnknownError,
    NotProfessionalError,
    NotShopOwnerError,
    RealizationLimitError,
    ShopAlreadyExistsError,
    ShopHiddenError,
    ShopIncompleteError,
    ShortCodeUnavailableError,
)
from .models import (
    CAPTION_MAX_LENGTH,
    DESCRIPTION_MAX_LENGTH,
    MAX_REALIZATIONS,
    Shop,
    ShopPhoto,
    ShopRealization,
)

logger = logging.getLogger(__name__)

SAME_PLACE_DEGREES = 0.001  # environ 100 m : préciser une position ne retire pas le badge
VISIT_MAX_METERS = 500  # distance au sol, borne incluse : preuve de présence d'un ambassadeur
MAX_SHORT_CODE_ATTEMPTS = 5
_UNSET: Any = object()  # distingue « non fourni » de « effacer » (None)


def _point(lat_lng: tuple[float, float] | None) -> Point | None:
    return None if lat_lng is None else Point(lat_lng[1], lat_lng[0], srid=4326)


def _drop_badge(shop: Shop) -> None:
    shop.field_verified_at = None
    shop.field_verified_location = None


def _recheck_badge(shop: Shop, before: tuple[int | None, Point | None]) -> None:
    """Retire « vérifié terrain » si la vitrine a quitté le quartier ou le lieu vérifiés.

    La comparaison porte sur le lieu de la vérification, pas sur la dernière position : une suite
    de petits déplacements finit donc par retirer le badge.
    """
    quartier_id, location = before
    if shop.field_verified_at is None:
        return
    if shop.quartier_id != quartier_id:
        _drop_badge(shop)
    elif shop.location is None:
        if location is not None:
            _drop_badge(shop)
    elif shop.field_verified_location is None:  # première position : elle devient la référence
        shop.field_verified_location = shop.location
    elif shop.field_verified_location.distance(shop.location) > SAME_PLACE_DEGREES:
        _drop_badge(shop)


def _locked_shops() -> QuerySet[Shop]:
    """Verrou de la ligne vitrine SEULE (`of=self`). Verrouiller aussi le propriétaire croiserait
    l'ordre « compte puis vitrine » de la suppression du compte (interblocage)."""
    return Shop.objects.select_for_update(of=("self",)).select_related("owner")


def _lock(shop: Shop) -> Shop:
    return _locked_shops().get(pk=shop.pk)


def _enforce_creation_quota(user: User) -> None:
    """Créations demandées par personne, échecs compris. Ouvert si Redis est indisponible."""
    try:
        result = hit(
            f"shop:create:quota:user:{user.pk}",
            limit=int(settings.SHOP_CREATE_LIMIT),
            window_seconds=int(settings.SHOP_CREATE_WINDOW_SECONDS),
        )
    except redis.RedisError:
        logger.error("shop_create_quota_unavailable")
        return
    if not result.allowed:
        raise RateLimitedError(retry_after=result.retry_after)


def _lock_creator(user: User) -> User:
    """Compte relu sous verrou avant de créer sa vitrine : attend une suppression, une suspension
    ou un changement de rôle en cours."""
    creator, refusal = professional.lock_shop_creator(user.pk)
    if refusal is professional.Refusal.DELETED:
        raise AccountDeletedError()
    if refusal is professional.Refusal.SUSPENDED:
        raise AccountDisabledError()
    if refusal is not None:
        raise NotProfessionalError(details={"reason": refusal.value})
    return creator


def ensure_can_manage(actor: User, shop: Shop) -> None:
    """Propriétaire seul. Un tiers n'apprend rien d'une vitrine qui n'est pas publique (404)."""
    if shop.owner_id != actor.pk:
        if not shop.is_public:
            raise ShopHiddenError()
        raise NotShopOwnerError()


def _change_status(shop: Shop, target: str) -> None:
    previous = shop.status
    shop.transition_to(target)
    publish_event("shop.status_changed", {"shop_id": shop.pk, "from": previous, "to": str(target)})


def _clean_description(description: str) -> str:
    return clean_public_paragraphs(description, DESCRIPTION_MAX_LENGTH)


def _insert_shop(owner: User, **fields: Any) -> Shop:
    """Insère la vitrine. Une collision de code court (UNIQUE) est retentée avec un nouveau tirage ;
    seule une vitrine déjà existante pour ce propriétaire est signalée comme telle."""
    for _ in range(MAX_SHORT_CODE_ATTEMPTS):
        try:
            with transaction.atomic():
                return Shop.objects.create(owner=owner, **fields)
        except IntegrityError:
            if Shop.objects.filter(owner=owner).exists():
                raise ShopAlreadyExistsError() from None
    raise ShortCodeUnavailableError()


@transaction.atomic
def create_shop(
    owner: User,
    *,
    name: str,
    description: str = "",
    trades: Sequence[Trade] = (),
    quartier: Quartier | None = None,
    location: tuple[float, float] | None = None,
    opening_hours: dict[str, Any] | None = None,
    phone: str = "",
    whatsapp_phone: str = "",
    public_profile_consent_version: str | None = None,
) -> Shop:
    """Crée la vitrine ; un client devient professionnel dans la même transaction (BE-068). Elle
    passe à « numéro vérifié » si le numéro du compte l'est. L'accord sur les informations
    publiques, s'il est transmis, est enregistré avec elle (BE-075) : sinon rien n'est créé. Un
    refus de sa version est jugé avant le quota, qu'il ne consomme pas."""
    if public_profile_consent_version is not None:
        legal_services.check_public_profile_version(public_profile_consent_version)
    _enforce_creation_quota(owner)
    creator = _lock_creator(owner)
    shop = _insert_shop(
        creator,
        name=name,
        description=_clean_description(description),
        quartier=quartier,
        location=_point(location),
        opening_hours=opening_hours or {},
        phone=phone,
        whatsapp_phone=whatsapp_phone,
    )
    if public_profile_consent_version is not None:
        legal_services.record_public_profile_consent(creator, public_profile_consent_version)
    professional.make_professional(creator)
    shop.trades.set(trades)
    publish_event("shop.created", {"shop_id": shop.pk})
    if creator.is_phone_verified:
        _change_status(shop, Shop.Status.PHONE_VERIFIED)
    return shop


@transaction.atomic
def update_shop(
    actor: User,
    shop: Shop,
    *,
    name: str = _UNSET,
    description: str = _UNSET,
    trades: Sequence[Trade] = _UNSET,
    quartier: Quartier | None = _UNSET,
    location: tuple[float, float] | None = _UNSET,
    opening_hours: dict[str, Any] = _UNSET,
    phone: str = _UNSET,
    whatsapp_phone: str = _UNSET,
) -> Shop:
    """Modifie les champs fournis (partiel). Une vitrine active reste complète."""
    locked = _lock(shop)
    ensure_can_manage(actor, locked)
    if locked.status == Shop.Status.CLOSED:
        raise InvalidShopTransitionError("Une vitrine fermée n'est plus modifiable.")
    if locked.status == Shop.Status.ACTIVE:
        blanked = {
            "name": name is not _UNSET and not name.strip(),
            "trades": trades is not _UNSET and not trades,
            "quartier": quartier is not _UNSET and quartier is None,
        }
        missing = [field for field, is_blank in blanked.items() if is_blank]
        if missing:
            raise ShopIncompleteError(missing)
    before = (locked.quartier_id, locked.location)
    fields = {
        "name": name,
        "description": description if description is _UNSET else _clean_description(description),
        "quartier": quartier,
        "opening_hours": opening_hours,
        "phone": phone,
        "whatsapp_phone": whatsapp_phone,
    }
    for attr, value in fields.items():
        if value is not _UNSET:
            setattr(locked, attr, value)
    if location is not _UNSET:
        locked.location = _point(location)
    _recheck_badge(locked, before)
    locked.save()
    if trades is not _UNSET:
        locked.trades.set(trades)
    return locked


@transaction.atomic
def activate_shop(actor: User, shop: Shop) -> Shop:
    locked = _lock(shop)
    ensure_can_manage(actor, locked)
    _change_status(locked, Shop.Status.ACTIVE)
    return locked


def _transition_by_id(shop_id: int, target: str) -> Shop:
    with transaction.atomic():
        locked = _locked_shops().get(pk=shop_id)
        _change_status(locked, target)
        return locked


def suspend_shop(shop_id: int) -> Shop:
    """Suspension par la modération (backoffice) : active -> suspendue."""
    return _transition_by_id(shop_id, Shop.Status.SUSPENDED)


def reinstate_shop(shop_id: int) -> Shop:
    """Levée de suspension : suspendue -> active (sous réserve d'une vitrine complète)."""
    return _transition_by_id(shop_id, Shop.Status.ACTIVE)


# ------------------------------------------------------------- galerie de réalisations (F-11)
def lock_for_media_write(actor: User, shop: Shop) -> Shop:
    """Verrou de la ligne vitrine : les écritures de la galerie et des photos sont sérialisées.

    `no_key` : une annonce qui tient la même photo peut encore désigner la vitrine (clé étrangère) ;
    un verrou complet provoquerait un interblocage."""
    rows = Shop.objects.select_for_update(of=("self",), no_key=True).select_related("owner")
    locked = rows.get(pk=shop.pk)
    ensure_can_manage(actor, locked)
    return locked


def lock_professional_owner(actor: User, shop: Shop, refused: str) -> Shop:
    """Avant de publier un contenu : compte relu sous verrou (ni la session ni le jeton ne disent
    son rôle du moment), puis vitrine (ordre général : comptes d'abord). `refused` : message
    rendu à un propriétaire qui n'est plus professionnel."""
    account, refusal = professional.lock_shop_creator(actor.pk)
    if refusal is professional.Refusal.DELETED:
        raise AccountDeletedError()
    if refusal is professional.Refusal.SUSPENDED:
        raise AccountDisabledError()
    locked = lock_for_media_write(account, shop)
    if account.role != User.Role.PRO:
        reason = str(account.role) if refusal is None else refusal.value
        raise NotProfessionalError(refused, details={"reason": reason})
    return locked


def ensure_open(shop: Shop) -> None:
    if shop.status == Shop.Status.CLOSED:
        raise InvalidShopTransitionError("Une vitrine fermée n'est plus modifiable.")


def _clean_caption(caption: str) -> str:
    """Légende publique : sans caractères invisibles, numéros de téléphone masqués."""
    return mask_phone_numbers(clean_public_text(caption))[:CAPTION_MAX_LENGTH].strip()


def ensure_media_attachable(actor: User, media_id: uuid.UUID) -> None:
    """Verrouille le média : le nettoyage des photos inutilisées attend ce rattachement."""
    states = media_services.media_states([media_id], owner_id=actor.pk, lock=True)
    state = states.get(media_id)
    if state is None:
        raise MediaUnknownError()
    if state == media_services.STATE_FAILED:
        raise MediaFailedError()
    if state != media_services.STATE_READY:
        raise MediaNotReadyError(details={"status": state})


@transaction.atomic
def add_realization(
    actor: User, shop: Shop, media_id: uuid.UUID, caption: str = ""
) -> tuple[ShopRealization, bool]:
    """Ajoute un média prêt en fin de galerie ; renvoie `(réalisation, créée)`.

    Rejouer la même demande (réseau instable) renvoie la réalisation existante.
    """
    locked = lock_professional_owner(actor, shop, "Ce compte ne peut pas ajouter de réalisation.")
    ensure_open(locked)
    caption = _clean_caption(caption)
    ensure_media_attachable(actor, media_id)
    existing = ShopRealization.objects.filter(media_id=media_id).first()
    if existing is not None:
        if existing.shop_id == locked.pk and existing.caption == caption:
            return existing, False
        raise MediaAlreadyUsedError()
    count = locked.realizations.count()
    if count >= MAX_REALIZATIONS:
        raise RealizationLimitError(details={"max": MAX_REALIZATIONS})
    realization = ShopRealization.objects.create(
        shop=locked, media_id=media_id, caption=caption, position=count
    )
    media_services.mark_used([media_id])
    return realization, True


@transaction.atomic
def update_realization_caption(
    actor: User, shop: Shop, realization_id: int, caption: str
) -> ShopRealization | None:
    locked = lock_professional_owner(actor, shop, "Ce compte ne peut pas modifier de légende.")
    ensure_open(locked)
    realization = locked.realizations.filter(pk=realization_id).first()
    # Un média qui n'est plus prêt rend la réalisation invisible : elle n'existe plus pour l'API.
    if realization is None or not media_services.public_images([realization.media_id]):
        return None
    realization.caption = _clean_caption(caption)
    realization.save(update_fields=["caption"])
    return realization


@transaction.atomic
def remove_realization(actor: User, shop: Shop, realization_id: int) -> bool:
    """Retire la réalisation et resserre les positions. Le média reste réutilisable ;
    inutilisé, il est supprimé après 7 jours (BE-021-d).

    Permis aussi sur une vitrine fermée : retirer un contenu est toujours possible.
    """
    locked = lock_for_media_write(actor, shop)
    realization = locked.realizations.filter(pk=realization_id).first()
    if realization is None:
        return False
    removed_at = realization.position
    realization.delete()
    locked.realizations.filter(position__gt=removed_at).update(position=F("position") - 1)
    return True


@transaction.atomic
def reorder_realizations(actor: User, shop: Shop, ids: Sequence[int]) -> list[ShopRealization]:
    """Applique l'ordre de `ids`, liste complète et sans doublon de la galerie (tout ou rien).

    « Complète » : les réalisations visibles. Celles dont le média n'est plus prêt, que le
    propriétaire ne voit pas, sont placées après.
    """
    locked = lock_for_media_write(actor, shop)
    ensure_open(locked)
    everything = list(locked.realizations.all())
    images = media_services.public_images([item.media_id for item in everything])
    visible = [item for item in everything if item.media_id in images]
    return apply_order(everything, visible, ids)


def apply_order[Item: (ShopPhoto, ShopRealization)](
    everything: Sequence[Item], visible: Sequence[Item], ids: Sequence[int], message: str = ""
) -> list[Item]:
    """Range les éléments `visible` dans l'ordre de `ids`, liste complète et sans doublon de ceux-ci
    (tout ou rien), et le reste après. Vitrine verrouillée par l'appelant."""
    items = {item.pk: item for item in visible}
    requested = set(ids)
    details = {
        "missing": [pk for pk in items if pk not in requested],
        "unknown": [pk for pk in dict.fromkeys(ids) if pk not in items],
        "duplicates": [pk for pk, count in Counter(ids).items() if count > 1],
    }
    if any(details.values()):
        raise InvalidOrderError(message or None, details=details)
    ordered: list[Item] = [items[pk] for pk in ids]
    hidden: list[Item] = [item for item in everything if item.pk not in items]
    for position, item in enumerate([*ordered, *hidden]):
        if item.position != position:
            item.position = position
            item.save(update_fields=["position"])
    return ordered


# ------------------------------------------------------- service public pour les autres modules
STATE_ACTIVE = str(Shop.Status.ACTIVE)
STATE_CLOSED = str(Shop.Status.CLOSED)
OWNER_DEFERRED = Shop.OWNER_DEFERRED


@dataclass(frozen=True)
class ShopRef:
    id: int
    status: str
    owner_id: int
    is_public: bool  # active, compte du propriétaire non désactivé


@dataclass(frozen=True)
class PlaceRef:
    code: str
    name: str


@dataclass(frozen=True)
class ShopSummary:
    """Ce qu'un autre module peut afficher d'une vitrine (ni contact ni propriétaire)."""

    id: int
    name: str
    quartier: PlaceRef | None
    commune: PlaceRef | None
    trades: list[str]
    status: str
    field_verified: bool
    rating_average: float | None
    rating_count: int


def matching_shop_ids(query: SearchQuery) -> list[int]:
    """Vitrines actives dont le nom ou un métier répond à la recherche plein texte."""
    return selectors.matching_shop_ids(query)


def _to_ref(shop: Shop) -> ShopRef:
    return ShopRef(id=shop.pk, status=shop.status, owner_id=shop.owner_id, is_public=shop.is_public)


def _ref(**lookup: int) -> ShopRef | None:
    rows = Shop.objects.select_related("owner").defer(*Shop.OWNER_DEFERRED)
    shop = rows.filter(**lookup).first()
    return None if shop is None else _to_ref(shop)


def owner_shop(owner_id: int) -> ShopRef | None:
    return _ref(owner_id=owner_id)


def rating_of(shop_id: int) -> tuple[float | None, int]:
    """Note actuelle de la vitrine : moyenne (nulle sans avis) et nombre d'avis comptés."""
    average, count = Shop.objects.values_list("rating_average", "rating_count").get(pk=shop_id)
    return None if average is None else float(average), count


def media_ids_in_use(media_ids: Sequence[uuid.UUID]) -> set[uuid.UUID]:
    """Médias d'une galerie ou des photos de vitrine (nettoyage des photos inutilisées)."""
    return selectors.media_ids_in_use(media_ids)


def shop_ref(shop_id: int) -> ShopRef | None:
    return _ref(pk=shop_id)


def lock_owner_shop(owner_id: int) -> tuple[ShopRef, bool] | None:
    """Vitrine du propriétaire, ligne verrouillée jusqu'à la fin de la transaction de l'appelant
    (une activation concurrente attend) ; le booléen dit si elle n'a jamais été active."""
    shop = _locked_shops().filter(owner_id=owner_id).first()
    if shop is None:
        return None
    never_active = shop.activated_at is None and shop.status in (
        Shop.Status.REGISTERED,
        Shop.Status.PHONE_VERIFIED,
    )
    return _to_ref(shop), never_active


def activation_date(shop_id: int) -> datetime | None:
    """Date de la PREMIÈRE activation (inchangée par une suspension puis un rétablissement)."""
    return Shop.objects.filter(pk=shop_id).values_list("activated_at", flat=True).first()


def is_active(shop_id: int) -> bool:
    return Shop.objects.filter(pk=shop_id, status=Shop.Status.ACTIVE).exists()


def visit_refusal(shop_id: int) -> str | None:
    """Pourquoi la vitrine ne peut pas être visitée (`closed`, `no_place`), sinon None.

    Verrouille la ligne jusqu'à la fin de la transaction de l'appelant : visites, déménagement et
    fermeture sont sérialisés.
    """
    shop = _locked_shops().filter(pk=shop_id).first()
    if shop is None or shop.status == Shop.Status.CLOSED:
        return "closed"
    return "no_place" if shop.quartier_id is None else None


def proximity_refusal(shop_id: int, position: tuple[float, float] | None) -> str | None:
    """Pourquoi `position` ne prouve pas une présence à la boutique (`no_location` : la vitrine
    n'en a pas ; `no_position` : aucune donnée ; `too_far`), sinon None.

    Seul le motif sort du module : ni la position de la boutique ni la distance. À appeler après
    `visit_refusal`, qui verrouille la ligne.
    """
    located = Shop.objects.filter(pk=shop_id, location__isnull=False)
    if not located.exists():
        return "no_location"
    if position is None:
        return "no_position"
    on_the_ground = Cast("location", output_field=PointField(geography=True))
    distance = located.values_list(Distance(on_the_ground, _point(position)), flat=True).get()
    return "too_far" if distance.m > VISIT_MAX_METERS else None


@transaction.atomic
def mark_field_verified(
    shop_id: int, at: datetime, *, visited: tuple[float, float] | None = None
) -> None:
    """Pose le badge « vérifié terrain », attaché à la position de la vitrine, à défaut à celle de
    la visite. Un badge déjà posé garde sa date et son lieu."""
    shop = _locked_shops().get(pk=shop_id)
    if shop.field_verified_at is None:
        shop.field_verified_at = at
        shop.field_verified_location = shop.location or _point(visited)
        shop.save(update_fields=["field_verified_at", "field_verified_location", "updated_at"])


@transaction.atomic
def clear_field_verification(shop_id: int) -> None:
    Shop.objects.filter(pk=shop_id).update(
        field_verified_at=None, field_verified_location=None, updated_at=timezone.now()
    )


def shop_summaries(shop_ids: Sequence[int]) -> dict[int, ShopSummary]:
    """Résumés en deux requêtes, quel que soit le nombre de vitrines."""
    return {shop.pk: _summary(shop) for shop in selectors.summary_shops(shop_ids)}


def _summary(shop: Shop) -> ShopSummary:
    quartier = shop.quartier
    return ShopSummary(
        id=shop.pk,
        name=shop.name,
        quartier=None if quartier is None else PlaceRef(quartier.code, quartier.name),
        commune=None
        if quartier is None
        else PlaceRef(quartier.commune.code, quartier.commune.name),
        status=shop.status,
        field_verified=shop.field_verified_at is not None,
        trades=[trade.code for trade in shop.trades.all()],
        rating_average=None if shop.rating_average is None else float(shop.rating_average),
        rating_count=shop.rating_count,
    )


def name_search_key(text: str) -> str:
    """Forme comparée d'un nom saisi (BE-076) : vide s'il n'en reste ni lettre ni chiffre."""
    return selectors.name_key(text)


def search_public_shops(
    *,
    key: str,
    trade: str | None,
    commune_id: int | None,
    quartier_id: int | None,
    after: tuple[int, int, int] | None,
    limit: int,
) -> list[tuple[int, int, int]]:
    """Vitrines en ligne : voir `selectors.search_public_shops`."""
    return selectors.search_public_shops(
        key=key,
        trade=trade,
        commune_id=commune_id,
        quartier_id=quartier_id,
        after=after,
        limit=limit,
    )


def public_shop_cards(
    shop_ids: Sequence[int],
) -> dict[int, tuple[ShopSummary, dict[str, media_services.PublicImage]]]:
    """Résumé et photo de couverture (la première prête, comme sur la page) des vitrines encore
    publiques, en un nombre fixe de requêtes."""
    public = selectors.public_shops().values("pk")
    shops = list(selectors.summary_shops(shop_ids).filter(pk__in=public).prefetch_related("photos"))
    media_ids = [p.media_id for shop in shops for p in shop.photos.all() if p.media_id is not None]
    images = media_services.public_images(media_ids)
    return {
        shop.pk: (
            _summary(shop),
            next(
                (images[p.media_id] for p in shop.photos.all() if p.media_id in images),
                {},
            ),
        )
        for shop in shops
    }


def moderated_shops(shop_ids: Sequence[int]) -> list[Shop]:
    """Vitrines en ligne ou suspendues, telles que la modération les voit."""
    visible = [Shop.Status.ACTIVE, Shop.Status.SUSPENDED]
    return list(Shop.objects.filter(pk__in=shop_ids, status__in=visible))


def lock_for_rating(shop_id: int) -> ShopRef:
    """Verrouille la vitrine : les changements de sa note se suivent (dans une transaction)."""
    shop = _locked_shops().get(pk=shop_id)
    return ShopRef(id=shop.pk, status=shop.status, owner_id=shop.owner_id, is_public=shop.is_public)


def set_rating(shop_id: int, *, average: float | None, count: int) -> None:
    """Note moyenne, calculée par `trust` (BE-034), vitrine verrouillée. Sans effet sur une
    vitrine fermée, dont la note est effacée."""
    rounded = None if average is None else Decimal(str(average)).quantize(Decimal("0.01"))
    Shop.objects.filter(pk=shop_id).exclude(status=Shop.Status.CLOSED).update(
        rating_average=rounded, rating_count=count
    )


# --------------------------------------------------------- suppression du compte (BE-015-a)
@transaction.atomic
def erase_owner_shop(user_id: int) -> None:
    """Ferme la vitrine d'un compte supprimé et efface tout ce qu'elle publiait. Rejouable.

    La ligne (identifiant, propriétaire anonymisé, code court, dates) est conservée : d'autres
    modules y font référence, et le code court d'un QR imprimé ne doit pas être réattribué.
    Les fichiers des médias de la galerie sont purgés par `listings`.
    """
    shop = _locked_shops().filter(owner_id=user_id).first()
    if shop is not None:
        _erase(shop)


@dataclass(frozen=True)
class ErasureReport:
    erased: int
    failed: int


def erase_leftover_shops(batch_size: int) -> ErasureReport:
    """Reprise des comptes anonymisés avant BE-015-a. Une transaction (un verrou) par vitrine,
    parcours par identifiant croissant : un échec n'arrête pas le reste et sera repris."""
    pending = selectors.shops_left_to_erase().order_by("pk").values_list("pk", "owner_id")
    erased = failed = last_pk = 0
    while batch := list(pending.filter(pk__gt=last_pk)[:batch_size]):
        for shop_id, owner_id in batch:
            try:
                erase_owner_shop(owner_id)
            except Exception as exc:
                failed += 1
                # Identifiant et type seuls : le message d'erreur peut contenir des données.
                logger.error("shop_erasure_failed shop=%s error=%s", shop_id, type(exc).__name__)
            else:
                erased += 1
        last_pk = batch[-1][0]
    return ErasureReport(erased=erased, failed=failed)


def _erase(shop: Shop) -> None:
    if shop.status != Shop.Status.CLOSED:
        _change_status(shop, Shop.Status.CLOSED)
    shop.name = shop.description = shop.phone = shop.whatsapp_phone = ""
    shop.quartier = None
    shop.location = None
    _drop_badge(shop)
    shop.opening_hours = {}
    shop.rating_average, shop.rating_count = None, 0
    shop.save(
        update_fields=[
            "name",
            "description",
            "phone",
            "whatsapp_phone",
            "quartier",
            "location",
            "field_verified_at",
            "field_verified_location",
            "opening_hours",
            "rating_average",
            "rating_count",
            "updated_at",
        ]
    )
    shop.trades.clear()
    shop.photos.all().delete()
    shop.realizations.all().delete()
    shop.daily_stats.all().delete()


# ------------------------------------------------------------------ QR code et lien court (F-12)
@dataclass(frozen=True)
class QrLinks:
    short_code: str
    short_url: str
    qr_url: str
    version: int
    rotated_at: datetime | None


def _qr_links(shop: Shop) -> QrLinks:
    return QrLinks(
        short_code=shop.short_code,
        short_url=qr.short_url(shop.short_code),
        qr_url=qr.qr_url(shop.pk, shop.qr_version),
        version=shop.qr_version,
        rotated_at=shop.qr_rotated_at,
    )


def _ensure_qr_allowed(actor: User, shop: Shop) -> None:
    ensure_can_manage(actor, shop)
    if shop.status == Shop.Status.CLOSED:
        raise InvalidShopTransitionError("Une vitrine fermée n'a plus de QR code.")


def get_qr_links(actor: User, shop: Shop) -> QrLinks:
    """Lien court et URL du QR courant (propriétaire seul)."""
    _ensure_qr_allowed(actor, shop)
    return _qr_links(shop)


def render_qr_image(actor: User, shop: Shop, kind: str) -> bytes:
    """Image PNG ou SVG du QR courant (propriétaire seul)."""
    _ensure_qr_allowed(actor, shop)
    return qr.render_image(qr.qr_url(shop.pk, shop.qr_version), kind)


@transaction.atomic
def rotate_qr(actor: User, shop: Shop) -> QrLinks:
    """Renouvelle le jeton du QR : les jetons précédents sont révoqués ; le lien court est conservé.

    Le verrou de ligne sérialise les rotations concurrentes (versions distinctes et consécutives).
    """
    locked = _lock(shop)
    _ensure_qr_allowed(actor, locked)
    locked.qr_version += 1
    locked.qr_rotated_at = timezone.now()
    locked.save(update_fields=["qr_version", "qr_rotated_at", "updated_at"])
    # Identifiants seuls : ni jeton ni donnée personnelle dans l'événement.
    publish_event("shop.qr_rotated", {"shop_id": locked.pk, "version": locked.qr_version})
    return _qr_links(locked)


def verify_qr_token(token: str) -> Shop:
    """Vitrine désignée par un jeton de QR valide (signature, version courante, vitrine publique).

    Point d'entrée de la confirmation des prestations (BE-032). Toute cause de refus (falsifié,
    révoqué, vitrine inconnue ou masquée) lève la même `InvalidQrTokenError`.
    """
    parsed = qr.read_token(token)
    if parsed is None:
        raise InvalidQrTokenError()
    shop_id, version = parsed
    shop = selectors.get_shop_row(shop_id)
    if shop is None or shop.qr_version != version or not shop.is_public:
        raise InvalidQrTokenError()
    return shop


def resolve_short_code(code: str) -> Shop | None:
    """Vitrine publique de ce lien court (insensible à la casse), sinon None (rien n'est révélé)."""
    normalized = qr.normalize_short_code(code)
    if normalized is None:
        return None
    return selectors.public_shops().filter(short_code=normalized).first()


def enforce_public_link_quota(client_ip: str) -> None:
    """Quota par IP des liens publics (anti-énumération). Ouvert si Redis est indisponible."""
    key = f"shop:link:quota:ip:{blind_index(ip_bucket(client_ip))}"
    try:
        result = hit(
            key,
            limit=int(settings.SHOP_LINK_IP_LIMIT),
            window_seconds=int(settings.SHOP_LINK_IP_WINDOW_SECONDS),
        )
    except redis.RedisError:
        logger.error("shop_link_quota_unavailable")
        return
    if not result.allowed:
        raise RateLimitedError(retry_after=result.retry_after)
