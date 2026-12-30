"""Logique métier des médias : URL présignée, enregistrement, traitement des miniatures."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta

import redis
from botocore.exceptions import BotoCoreError, ClientError
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.core.exceptions import RateLimitedError
from apps.core.outbox import publish_event
from apps.core.rate_limit import hit

from . import imaging, selectors
from .errors import (
    FileTooLargeError,
    InvalidImageError,
    NotProfessionalError,
    UploadMissingError,
)
from .models import STORAGE_ERROR, VARIANT_WIDTHS, Media, master_key, media_prefix, variant_key
from .storage import (
    ObjectDeletionError,
    ObjectNotFoundError,
    ObjectTooLargeError,
    PresignedPost,
    get_storage,
)

logger = logging.getLogger(__name__)

EVENT_UPLOADED = "media.uploaded"
EVENT_READY = "media.ready"  # miniatures disponibles
EVENT_FAILED = "media.failed"  # un média envoyé ne sera pas traité
SNIFF_BYTES = 16
RETRY_BATCH_SIZE = 500
_THROTTLING_CODES = frozenset(
    {"SlowDown", "Throttling", "ThrottlingException", "RequestLimitExceeded", "RequestTimeout"}
)


class MediaNotFoundError(Exception):
    pass


@dataclass(frozen=True)
class UploadTicket:
    media: Media
    post: PresignedPost
    expires_in: int
    max_bytes: int


def _enforce_upload_quota(user: User) -> None:
    try:
        result = hit(
            f"media:upload:quota:user:{user.pk}",
            limit=int(settings.MEDIA_UPLOAD_LIMIT),
            window_seconds=int(settings.MEDIA_UPLOAD_WINDOW_SECONDS),
        )
    except redis.RedisError:
        logger.error("media_upload_quota_unavailable")
        return
    if not result.allowed:
        raise RateLimitedError(retry_after=result.retry_after)


def _require_professional(user: User) -> None:
    """Critère de la vitrine (BE-020) : rôle `pro`. Contrôlé avant le quota (refus sans coût)."""
    if user.role != User.Role.PRO:
        raise NotProfessionalError()


def create_upload(user: User, *, content_type: str, size: int) -> UploadTicket:
    """Enregistre un média « en attente » et émet l'URL présignée (type et taille imposés)."""
    _require_professional(user)
    _enforce_upload_quota(user)
    media_id = uuid.uuid4()
    key = f"uploads/{user.pk}/{media_id}"
    expires_in = int(settings.MEDIA_UPLOAD_URL_TTL_SECONDS)
    max_bytes = int(settings.MEDIA_MAX_BYTES)
    post = get_storage().presign_post(
        key, content_type=content_type, max_bytes=max_bytes, expires_in=expires_in
    )
    media = Media.objects.create(
        id=media_id, owner=user, content_type=content_type, declared_size=size, original_key=key
    )
    return UploadTicket(media=media, post=post, expires_in=expires_in, max_bytes=max_bytes)


def _fail(media: Media, reason: str) -> bool:
    """Passe en échec sous verrou de ligne, sauf si le média a déjà quitté pending/uploaded.

    Un état final (ready, failed) n'est jamais écrasé, même si l'instance passée est périmée.
    Retourne True si le média vient de passer en échec (alors l'original refusé est supprimé).
    """
    with transaction.atomic():
        locked = Media.objects.select_for_update().get(pk=media.pk)
        if locked.status not in (Media.Status.PENDING, Media.Status.UPLOADED):
            return False
        was_uploaded = locked.status == Media.Status.UPLOADED  # sinon rien ne l'attend
        locked.failure_reason = reason
        locked.save(update_fields=["failure_reason", "updated_at"])
        locked.transition_to(Media.Status.FAILED)
        if was_uploaded:
            publish_event(EVENT_FAILED, {"media_id": str(locked.pk)})
    if reason != STORAGE_ERROR:  # sinon l'original sert à la reprise ; le cycle de vie le purge
        _delete_original_quietly(media.original_key)
    return True


def _delete_original_quietly(key: str) -> None:
    """Suppression au mieux : un stockage en panne ne doit pas masquer le refus du fichier.

    Un original resté en place est purgé par la règle de cycle de vie du bucket (`uploads/`).
    """
    try:
        get_storage().delete(key)
    except Exception:
        logger.warning("media_original_cleanup_failed")


def give_up_processing(media_id: uuid.UUID) -> None:
    """Abandon après épuisement des réessais (ou erreur définitive du stockage)."""
    media = Media.objects.filter(pk=media_id).first()
    if media is None:
        return
    if media.status == Media.Status.DELETED:
        # Nettoyage RGPD d'un worker tardif impossible : trace pour l'exploitation, sans état.
        logger.error("media_cleanup_gave_up", extra={"media_id": str(media.pk)})
        return
    _fail(media, STORAGE_ERROR)


def describe_storage_failure(error: BaseException) -> dict[str, object]:
    """Champs de log structuré : nombre d'objets restants et codes d'erreur, rien de plus."""
    if isinstance(error, ObjectDeletionError):
        fields: dict[str, object] = {
            "failed_objects": len(error.failures),
            "error_codes": ",".join(sorted({code for _key, code in error.failures})),
        }
        if isinstance(error, PurgeIncompleteError):
            fields["remaining_media"] = error.remaining_media
        return fields
    return {"failed_objects": 0, "error_codes": type(error).__name__}


def is_storage_error(error: BaseException) -> bool:
    return isinstance(error, BotoCoreError | ClientError | OSError | ObjectDeletionError)


def is_transient_storage_error(error: BaseException) -> bool:
    """Erreur qui mérite un réessai : réseau, délai dépassé, 5xx, limitation de débit."""
    if isinstance(error, ClientError):
        meta = error.response.get("ResponseMetadata", {})
        code = str(error.response.get("Error", {}).get("Code", ""))
        return int(meta.get("HTTPStatusCode", 0)) >= 500 or code in _THROTTLING_CODES
    return isinstance(error, BotoCoreError | OSError | ObjectDeletionError)


def complete_upload(user: User, media_id: uuid.UUID) -> Media:
    """Enregistre l'envoi : contrôle l'objet déposé puis publie `media.uploaded` (outbox).

    Idempotent : un média déjà enregistré est renvoyé tel quel.
    """
    _require_professional(user)
    media = selectors.get_media_of(user.pk, media_id)
    if media is None:
        raise MediaNotFoundError
    if media.status != Media.Status.PENDING:
        return media
    store = get_storage()
    info = store.head(media.original_key)
    if info is None:
        raise UploadMissingError
    if info.size > int(settings.MEDIA_MAX_BYTES):
        _fail(media, "file_too_large")
        raise FileTooLargeError
    sniffed = imaging.sniff_content_type(store.get_head(media.original_key, length=SNIFF_BYTES))
    if sniffed is None or sniffed != media.content_type:
        _fail(media, "invalid_image")
        raise InvalidImageError
    with transaction.atomic():
        locked = Media.objects.select_for_update().get(pk=media.pk)
        if locked.status != Media.Status.PENDING:  # une autre requête l'a déjà enregistré
            return locked
        locked.transition_to(Media.Status.UPLOADED)
        publish_event(EVENT_UPLOADED, {"media_id": str(locked.pk)})
    return locked


def process_media(media_id: uuid.UUID) -> None:
    """Génère les miniatures. Idempotent : sans effet hors de l'état « envoyé ».

    Un média déjà `deleted` (compte anonymisé) n'est jamais retraité : on termine seulement le
    nettoyage de ses objets, ce qui rend rejouable un nettoyage interrompu.
    """
    media = Media.objects.filter(
        pk=media_id,
        status__in=(Media.Status.UPLOADED, Media.Status.READY, Media.Status.DELETED),
    ).first()
    if media is None:
        return
    store = get_storage()
    if media.status == Media.Status.DELETED:
        _delete_objects(media)
        return
    if media.status == Media.Status.READY:
        # Redélivrance : on ne retraite rien, mais on termine le nettoyage de l'original (GPS)
        # si la suppression avait échoué après le passage en « prêt ».
        store.delete(media.original_key)
        return
    try:
        data = store.get(media.original_key, max_bytes=int(settings.MEDIA_MAX_BYTES))
        result = imaging.process(data)
    except ObjectTooLargeError:
        _fail(media, "file_too_large")
        return
    except ObjectNotFoundError:
        _fail(media, "upload_missing")
        return
    except imaging.ImageRejectedError as error:
        _fail(media, error.reason)
        return
    # La copie maîtresse d'abord : un média « prêt » en a toujours une (régénération possible).
    store.put(master_key(media.pk), result.master, content_type="image/webp")
    for width in VARIANT_WIDTHS:
        store.put(variant_key(media.pk, width), result.variants[width], content_type="image/webp")
    with transaction.atomic():
        locked = Media.objects.select_for_update().get(pk=media.pk)
        proceed = locked.status == Media.Status.UPLOADED
        if proceed:
            locked.width, locked.height = result.width, result.height
            locked.save(update_fields=["width", "height", "updated_at"])
            locked.transition_to(Media.Status.READY)
            publish_event(EVENT_READY, {"media_id": str(locked.pk)})
    if not proceed:
        if locked.status == Media.Status.DELETED:  # compte anonymisé pendant le traitement
            _delete_objects(locked)  # hors transaction ; un échec relance la tâche (cf. ci-dessus)
        return
    # L'original contient les métadonnées (GPS) : on ne le garde pas. Si cette suppression échoue,
    # l'erreur remonte, la tâche est rejouée et l'état « prêt » déclenche le nettoyage ci-dessus.
    store.delete(media.original_key)


def _delete_objects(media: Media) -> None:
    store = get_storage()
    store.delete(media.original_key)
    store.delete(master_key(media.pk))
    store.delete_prefix(media_prefix(media.pk))  # toutes les tailles, y compris ajoutées après coup


class PurgeIncompleteError(ObjectDeletionError):
    """Des médias d'un compte n'ont pas pu être purgés ; les autres l'ont été (reprise possible)."""

    def __init__(self, remaining_media: int, failures: tuple[tuple[str, str], ...] = ()) -> None:
        super().__init__(failures)
        self.remaining_media = remaining_media
        self.args = (f"Purge incomplète : {remaining_media} média(s) restant(s).",)


def purge_account_media(media_id: uuid.UUID) -> bool:
    """Purge un média d'un compte supprimé ; faux si le compte est vivant. La suppression d'un
    compte est définitive : le contrôle n'a pas besoin de verrou."""
    if not selectors.unpurged_account_media().filter(pk=media_id).exists():
        return False
    _purge_one(media_id)
    return True


def _purge_one(media_id: uuid.UUID) -> None:
    """Purge un média : état `deleted` sous verrou, puis objets effacés, puis marqueur posé."""
    with transaction.atomic():
        locked = Media.objects.select_for_update().get(pk=media_id)
        if locked.purged_at is not None:  # purgé entre-temps par une autre exécution
            return
        if locked.status != Media.Status.DELETED:
            locked.transition_to(Media.Status.DELETED)
    erase_deleted(locked)


def erase_deleted(media: Media) -> None:
    """Efface les objets d'un média déjà `deleted`, puis pose le marqueur (hors transaction)."""
    _delete_objects(media)
    Media.objects.filter(pk=media.pk).update(purged_at=timezone.now())


def purge_user_media(user_id: int) -> None:
    """Supprime les médias d'un compte anonymisé (RGPD) : état `deleted`, puis objets effacés.

    Chaque média est traité isolément : un échec n'empêche pas les suivants. Les médias en échec
    gardent `purged_at` nul et sont repris à l'essai suivant ; les médias déjà purgés ne sont plus
    touchés (idempotent). Si des médias restent, lève `PurgeIncompleteError` (réessai de la tâche).
    """
    pending = Media.objects.filter(owner_id=user_id, purged_at__isnull=True)
    failures: list[tuple[str, str]] = []
    remaining = 0
    unexpected: Exception | None = None
    for media_id in list(pending.order_by("created_at").values_list("pk", flat=True)):
        try:
            _purge_one(media_id)
        except Exception as error:
            remaining += 1
            if isinstance(error, ObjectDeletionError):
                failures.extend(error.failures)
            elif is_storage_error(error):
                failures.append(("", type(error).__name__))
            else:
                unexpected = unexpected or error
    if unexpected is not None:
        raise unexpected
    if remaining:
        raise PurgeIncompleteError(remaining, tuple(failures))


def variant_urls(media: Media) -> dict[str, str]:
    """URL publiques des miniatures (vide tant que le média n'est pas prêt)."""
    if media.status != Media.Status.READY:
        return {}
    store = get_storage()
    return {str(w): store.public_url(variant_key(media.pk, w)) for w in VARIANT_WIDTHS}


def _check_widths(widths: Sequence[int]) -> None:
    for width in widths:
        if not imaging.MIN_WIDTH <= width <= imaging.MAX_WIDTH:
            raise ValueError(
                f"width hors limites ({imaging.MIN_WIDTH}-{imaging.MAX_WIDTH}) : {width}"
            )


def regenerate_variants(media_id: uuid.UUID | str, widths: Sequence[int] = VARIANT_WIDTHS) -> bool:
    """Régénère des miniatures depuis la copie maîtresse privée (jamais depuis l'original).

    Idempotent : mêmes entrées, mêmes objets. Retourne False (sans erreur) si le média est
    inconnu, pas « prêt » ou sans copie maîtresse. Permet de produire de nouvelles tailles sans
    redemander les fichiers aux professionnels.
    """
    _check_widths(widths)
    media = Media.objects.filter(pk=media_id, status=Media.Status.READY).first()
    if media is None:
        return False
    store = get_storage()
    try:
        master = store.get(master_key(media.pk), max_bytes=int(settings.MEDIA_MAX_BYTES))
    except ObjectNotFoundError:
        logger.warning("media_master_missing", extra={"media_id": str(media.pk)})
        return False
    variants = imaging.variants_from_master(master, widths)
    for width in widths:
        store.put(variant_key(media.pk, width), variants[width], content_type="image/webp")
    if not Media.objects.filter(pk=media.pk, status=Media.Status.READY).exists():
        # Média supprimé (RGPD) pendant la régénération : on ne laisse aucun objet orphelin.
        _delete_objects(media)
        return False
    return True


def retry_storage_failures() -> int:
    """Remet en traitement les médias en échec pour `storage_error` dont l'original existe encore.

    Une erreur définitive du stockage (droits, bucket absent) est un problème de configuration,
    pas du fichier : une fois corrigé, ces médias repartent via l'outbox (`media.uploaded`).
    Idempotent. Fenêtre : `MEDIA_RETRY_WINDOW_HOURS` (inférieure à la règle de cycle de vie).
    Retourne le nombre de médias relancés ; une panne du stockage remonte (relancer plus tard).
    """
    since = timezone.now() - timedelta(hours=int(settings.MEDIA_RETRY_WINDOW_HOURS))
    candidates = Media.objects.filter(
        status=Media.Status.FAILED, failure_reason=STORAGE_ERROR, created_at__gte=since
    ).order_by("created_at")[:RETRY_BATCH_SIZE]
    store = get_storage()
    requeued = 0
    for media in candidates:
        if store.head(media.original_key) is None:
            continue
        with transaction.atomic():
            locked = Media.objects.select_for_update().get(pk=media.pk)
            if locked.status != Media.Status.FAILED or locked.failure_reason != STORAGE_ERROR:
                continue
            locked.transition_to(Media.Status.UPLOADED)  # le modèle exige failure_reason inchangé
            locked.failure_reason = ""
            locked.save(update_fields=["failure_reason", "updated_at"])
            publish_event(EVENT_UPLOADED, {"media_id": str(locked.pk)})
        requeued += 1
    return requeued


# ------------------------------------------------------- service public pour les autres modules
STATE_READY = str(Media.Status.READY)
STATE_PENDING = str(Media.Status.PENDING)
STATE_UPLOADED = str(Media.Status.UPLOADED)
STATE_FAILED = str(Media.Status.FAILED)


@dataclass(frozen=True)
class PublicImage:
    url: str
    width: int
    height: int


def media_state(owner_id: int, media_id: uuid.UUID) -> str | None:
    """État du média de `owner_id` ; None s'il est inconnu, supprimé ou à un autre compte."""
    media = selectors.get_media_of(owner_id, media_id)
    return None if media is None else str(media.status)


def media_states(
    media_ids: Sequence[uuid.UUID], *, owner_id: int | None = None, lock: bool = False
) -> dict[uuid.UUID, str]:
    """États des médias (ceux d'`owner_id` si précisé) ; les supprimés et inconnus sont absents.

    `lock` (dans une transaction) verrouille les lignes dans l'ordre des identifiants : le worker
    ne peut pas faire changer un état tant que l'appelant n'a pas validé.
    """
    return dict(selectors.media_states(media_ids, owner_id=owner_id, lock=lock))


def mark_used(media_ids: Sequence[uuid.UUID]) -> None:
    """À appeler à chaque rattachement, lignes verrouillées (`media_states(lock=True)`) : le délai
    avant suppression repartira du prochain retrait."""
    Media.objects.filter(pk__in=media_ids, unused_since__isnull=False).update(unused_since=None)


def public_images(media_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, dict[str, PublicImage]]:
    """Miniatures publiques des médias « prêts » (les autres sont absents du résultat).

    Une seule requête quel que soit le nombre de médias ; seules des clés `media/` sont exposées.
    """
    store = get_storage()
    result: dict[uuid.UUID, dict[str, PublicImage]] = {}
    for media in selectors.ready_media(media_ids):
        images = {}
        for variant in VARIANT_WIDTHS:
            width, height = imaging.variant_size(media.width or 1, media.height or 1, variant)
            url = store.public_url(variant_key(media.pk, variant))
            images[str(variant)] = PublicImage(url=url, width=width, height=height)
        result[media.pk] = images
    return result
