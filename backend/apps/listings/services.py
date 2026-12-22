"""Logique métier des médias : URL présignée, enregistrement, traitement des miniatures."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass

import redis
from django.conf import settings
from django.db import transaction

from apps.accounts.models import User
from apps.core.exceptions import RateLimitedError
from apps.core.outbox import publish_event
from apps.core.rate_limit import hit

from . import imaging, selectors
from .errors import FileTooLargeError, InvalidImageError, UploadMissingError
from .models import VARIANT_WIDTHS, Media, variant_key
from .storage import ObjectNotFoundError, ObjectTooLargeError, PresignedPost, get_storage

logger = logging.getLogger(__name__)

EVENT_UPLOADED = "media.uploaded"
SNIFF_BYTES = 16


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


def create_upload(user: User, *, content_type: str, size: int) -> UploadTicket:
    """Enregistre un média « en attente » et émet l'URL présignée (type et taille imposés)."""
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
        locked.failure_reason = reason
        locked.save(update_fields=["failure_reason", "updated_at"])
        locked.transition_to(Media.Status.FAILED)
    get_storage().delete(media.original_key)
    return True


def complete_upload(user: User, media_id: uuid.UUID) -> Media:
    """Enregistre l'envoi : contrôle l'objet déposé puis publie `media.uploaded` (outbox).

    Idempotent : un média déjà enregistré est renvoyé tel quel.
    """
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
    """Génère les miniatures. Idempotent : sans effet hors de l'état « envoyé »."""
    media = Media.objects.filter(pk=media_id, status=Media.Status.UPLOADED).first()
    if media is None:
        return
    store = get_storage()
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
    for width in VARIANT_WIDTHS:
        store.put(variant_key(media.pk, width), result.variants[width], content_type="image/webp")
    with transaction.atomic():
        locked = Media.objects.select_for_update().get(pk=media.pk)
        if locked.status != Media.Status.UPLOADED:
            return
        locked.width, locked.height = result.width, result.height
        locked.save(update_fields=["width", "height", "updated_at"])
        locked.transition_to(Media.Status.READY)
    store.delete(
        media.original_key
    )  # l'original contient les métadonnées (GPS) : on ne le garde pas


def variant_urls(media: Media) -> dict[str, str]:
    """URL publiques des miniatures (vide tant que le média n'est pas prêt)."""
    if media.status != Media.Status.READY:
        return {}
    store = get_storage()
    return {str(w): store.public_url(variant_key(media.pk, w)) for w in VARIANT_WIDTHS}
