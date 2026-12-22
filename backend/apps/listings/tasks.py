"""Tâches Celery des médias."""

import uuid

from celery import shared_task

from . import services


@shared_task(
    name="apps.listings.tasks.process_media",
    autoretry_for=(OSError, ConnectionError),
    retry_backoff=True,
    max_retries=5,
)
def process_media(media_id: str) -> None:
    """Miniatures WebP 200/600/1200 px sans métadonnées ; rejouable sans effet de bord."""
    try:
        parsed = uuid.UUID(media_id)
    except ValueError:
        return
    services.process_media(parsed)
