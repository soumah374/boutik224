"""Lectures des médias."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from django.db.models import QuerySet

from .models import Media


def get_media_of(owner_id: int, media_id: uuid.UUID) -> Media | None:
    return (
        Media.objects.filter(pk=media_id, owner_id=owner_id)
        .exclude(status=Media.Status.DELETED)
        .first()
    )


def unpurged_account_media() -> QuerySet[Media]:
    """Médias de comptes supprimés dont les fichiers ne sont pas encore effacés."""
    return Media.objects.filter(purged_at__isnull=True, owner__anonymized_at__isnull=False)


def ready_media(media_ids: Sequence[uuid.UUID]) -> QuerySet[Media]:
    return Media.objects.filter(pk__in=media_ids, status=Media.Status.READY)


def media_states(
    media_ids: Sequence[uuid.UUID], *, owner_id: int | None, lock: bool
) -> QuerySet[Media, tuple[uuid.UUID, str]]:
    queryset = Media.objects.filter(pk__in=media_ids).exclude(status=Media.Status.DELETED)
    if owner_id is not None:
        queryset = queryset.filter(owner_id=owner_id)
    if lock:
        queryset = queryset.select_for_update().order_by("pk")
    return queryset.values_list("pk", "status")
