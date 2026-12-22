"""Lectures des médias."""

from __future__ import annotations

import uuid

from .models import Media


def get_media_of(owner_id: int, media_id: uuid.UUID) -> Media | None:
    return (
        Media.objects.filter(pk=media_id, owner_id=owner_id)
        .exclude(status=Media.Status.DELETED)
        .first()
    )
