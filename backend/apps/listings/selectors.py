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


def ready_media(media_ids: Sequence[uuid.UUID]) -> QuerySet[Media]:
    return Media.objects.filter(pk__in=media_ids, status=Media.Status.READY)
