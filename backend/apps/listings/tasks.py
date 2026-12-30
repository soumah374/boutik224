"""Tâches Celery des médias et des annonces."""

import logging
import uuid
from collections.abc import Callable
from typing import Any

from celery import shared_task
from django.conf import settings

from . import boost_services, cleanup_services, lifecycle_services, listing_services, services

logger = logging.getLogger(__name__)

MAX_BACKOFF_SECONDS = 300
CONTINUATION_DELAY_SECONDS = 60


def _run_with_storage_retries(
    task: Any, work: Callable[[], None], give_up: Callable[[Exception], None]
) -> None:
    """Exécute `work` ; réessais bornés avec attente exponentielle sur erreur transitoire du
    stockage ; `give_up` est appelé sur erreur définitive ou après épuisement des réessais.
    Toute autre exception remonte."""
    try:
        work()
    except Exception as error:
        if not services.is_storage_error(error):
            raise
        max_retries = int(settings.MEDIA_PROCESS_MAX_RETRIES)
        if not services.is_transient_storage_error(error) or task.request.retries >= max_retries:
            give_up(error)
            return
        raise task.retry(
            exc=error,
            max_retries=max_retries,
            countdown=min(5 * 2**task.request.retries, MAX_BACKOFF_SECONDS),
        ) from error


@shared_task(bind=True, name="apps.listings.tasks.process_media")
def process_media(self: Any, media_id: str) -> None:
    """Miniatures WebP 200/600/1200 px sans métadonnées ; rejouable sans effet de bord.

    Erreurs transitoires du stockage : réessais bornés (`MEDIA_PROCESS_MAX_RETRIES`) ; après
    épuisement, ou sur une erreur définitive (droits, bucket absent), le média passe en échec
    (`storage_error`) : il ne reste jamais bloqué en « envoyé ».
    """
    try:
        parsed = uuid.UUID(media_id)
    except ValueError:
        return
    _run_with_storage_retries(
        self,
        lambda: services.process_media(parsed),
        lambda _error: services.give_up_processing(parsed),
    )


@shared_task(bind=True, name="apps.listings.tasks.purge_user_media")
def purge_user_media(self: Any, user_id: int) -> None:
    """Suppression RGPD des médias d'un compte anonymisé (réessais bornés, puis erreur visible)."""

    def raise_error(error: Exception) -> None:
        # Trace exploitable (alerte) : des objets d'un compte anonymisé peuvent subsister.
        logger.error(
            "media_purge_gave_up",
            extra={"user_id": user_id, **services.describe_storage_failure(error)},
        )
        raise error

    _run_with_storage_retries(self, lambda: services.purge_user_media(user_id), raise_error)


@shared_task(name="apps.listings.tasks.resume_processing_listings")
def resume_processing_listings() -> None:
    """Reprise périodique (beat) des annonces restées « en traitement »."""
    listing_services.resume_processing_listings()


@shared_task(name="apps.listings.tasks.sync_listing_boosts")
def sync_listing_boosts() -> None:
    """Boosts : fin automatique (beat, chaque minute) ; rejouable."""
    boost_services.sync_boosts()


@shared_task(name="apps.listings.tasks.apply_listing_lifecycle")
def apply_listing_lifecycle() -> None:
    """Expiration et archivage (beat, quotidien). Interrompue par son budget de temps, elle se
    replanifie tant qu'elle avance ; rejouable sans effet de bord."""
    report = lifecycle_services.apply_lifecycle()
    logger.info(
        "listing_lifecycle expired=%s archived=%s failed=%s interrupted=%s",
        report.expired,
        report.archived,
        report.failed,
        report.interrupted,
    )
    if report.interrupted and report.expired + report.archived:
        apply_listing_lifecycle.apply_async(countdown=CONTINUATION_DELAY_SECONDS)


@shared_task(name="apps.listings.tasks.cleanup_unused_media")
def cleanup_unused_media() -> None:
    """Suppression des photos inutilisées (beat, toutes les heures) ; rejouable."""
    report = cleanup_services.cleanup_unused_media()
    logger.info(
        "media_cleanup purged=%s failed=%s interrupted=%s",
        report.purged,
        report.failed,
        report.interrupted,
    )


@shared_task(name="apps.listings.tasks.resume_account_purges")
def resume_account_purges() -> None:
    """Reprise des purges de comptes supprimés (beat, toutes les heures) ; rejouable."""
    report = cleanup_services.resume_account_purges()
    if report.purged or report.failed or report.interrupted:
        logger.warning(
            "account_media_purge purged=%s failed=%s interrupted=%s",
            report.purged,
            report.failed,
            report.interrupted,
        )
