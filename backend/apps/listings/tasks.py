"""Tâches Celery des médias."""

import uuid

from celery import shared_task
from django.conf import settings

from . import services

MAX_BACKOFF_SECONDS = 300


@shared_task(bind=True, name="apps.listings.tasks.process_media")
def process_media(self, media_id: str) -> None:  # type: ignore[no-untyped-def]
    """Miniatures WebP 200/600/1200 px sans métadonnées ; rejouable sans effet de bord.

    Erreurs transitoires du stockage : réessais bornés (`MEDIA_PROCESS_MAX_RETRIES`) avec
    attente exponentielle ; après épuisement, ou sur une erreur définitive (droits, bucket
    absent), le média passe en échec (`storage_error`) : il ne reste jamais bloqué en « envoyé ».
    """
    try:
        parsed = uuid.UUID(media_id)
    except ValueError:
        return
    try:
        services.process_media(parsed)
    except Exception as error:
        if not services.is_storage_error(error):
            raise
        max_retries = int(settings.MEDIA_PROCESS_MAX_RETRIES)
        if not services.is_transient_storage_error(error) or self.request.retries >= max_retries:
            services.give_up_processing(parsed)
            return
        raise self.retry(
            exc=error,
            max_retries=max_retries,
            countdown=min(5 * 2**self.request.retries, MAX_BACKOFF_SECONDS),
        ) from error
