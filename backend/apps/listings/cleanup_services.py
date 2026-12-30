"""Nettoyage des médias qui ne servent plus (BE-021-d).

Chaque passage constate d'abord ce qui sert : un média inutilisé reçoit `unused_since`, un média
utilisé la perd. Il supprime ensuite ceux qui sont inutilisés depuis plus de
`MEDIA_UNUSED_RETENTION_DAYS`, après avoir revérifié l'usage sous le verrou du média : c'est ce
même verrou que prend tout rattachement, donc une photo en cours de réutilisation est gardée.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Count, Min, QuerySet
from django.utils import timezone

from apps.core.backlog_metrics import age_seconds
from apps.shops import services as shop_services

from . import listing_selectors, selectors, services
from .models import Media

logger = logging.getLogger(__name__)


@dataclass
class CleanupReport:
    purged: int = 0
    failed: int = 0  # à reprendre au prochain passage


def media_in_use(media_ids: Sequence[uuid.UUID]) -> set[uuid.UUID]:
    """Médias qui servent quelque part. Tout nouvel usage doit être ajouté ICI (un test refuse un
    modèle inconnu)."""
    return listing_selectors.media_ids_in_use(media_ids) | shop_services.media_ids_in_use(media_ids)


def refresh_unused_dates() -> None:
    """Date le début d'inutilisation de chaque média, par lots d'identifiants croissants."""
    size = int(settings.MEDIA_CLEANUP_BATCH_SIZE)
    media = Media.objects.exclude(status=Media.Status.DELETED).order_by("pk")
    rows = list(media.values_list("pk", "unused_since")[:size])
    while rows:
        used = media_in_use([pk for pk, _ in rows])
        newly_unused = [pk for pk, since in rows if since is None and pk not in used]
        services.mark_used([pk for pk, since in rows if since is not None and pk in used])
        Media.objects.filter(pk__in=newly_unused, unused_since__isnull=True).update(
            unused_since=timezone.now()
        )
        rows = list(media.filter(pk__gt=rows[-1][0]).values_list("pk", "unused_since")[:size])


def purge_unused(media_id: uuid.UUID, *, before: datetime) -> bool:
    """Supprime ce média s'il est inutilisé depuis `before` au plus tard ; vrai si c'est fait.
    Rejouable : un stockage en échec laisse `purged_at` nul."""
    with transaction.atomic():
        locked = Media.objects.select_for_update().get(pk=media_id)
        since = locked.unused_since
        if locked.purged_at is not None or since is None or since > before:
            return False
        if media_in_use([media_id]):
            services.mark_used([media_id])
            return False
        if locked.status != Media.Status.DELETED:
            locked.transition_to(Media.Status.DELETED)
    services.erase_deleted(locked)
    return True


def cleanup_unused_media() -> CleanupReport:
    """Un passage : dates à jour, puis un lot de suppressions, chacune isolée des autres."""
    refresh_unused_dates()
    before = timezone.now() - timedelta(days=int(settings.MEDIA_UNUSED_RETENTION_DAYS))
    due = Media.objects.filter(unused_since__lte=before, purged_at__isnull=True)
    return _purge_batch(due, lambda media_id: purge_unused(media_id, before=before))


def resume_account_purges() -> CleanupReport:
    """Reprend la purge des comptes supprimés que `purge_user_media` a abandonnée (BE-021-e)."""
    return _purge_batch(selectors.unpurged_account_media(), services.purge_account_media)


def account_purge_backlog() -> dict[str, float]:
    """Mesures : médias de comptes supprimés encore à effacer, et retard du plus ancien."""
    found = selectors.unpurged_account_media().aggregate(
        count=Count("pk"), oldest=Min("owner__anonymized_at")
    )
    return {
        "boutik_account_media_unpurged": found["count"],
        "boutik_account_media_unpurged_age_seconds": age_seconds(found["oldest"]),
    }


def _purge_batch(due: QuerySet[Media], purge: Callable[[uuid.UUID], bool]) -> CleanupReport:
    """Un lot, chaque média isolé des autres."""
    # Les échecs, dont `updated_at` vient de bouger, passent derrière les autres.
    batch = due.order_by("updated_at", "pk").values_list("pk", flat=True)
    report = CleanupReport()
    for media_id in list(batch[: int(settings.MEDIA_CLEANUP_BATCH_SIZE)]):
        try:
            report.purged += purge(media_id)
        except Exception as error:
            report.failed += 1
            Media.objects.filter(pk=media_id).update(updated_at=timezone.now())
            # Ni clé ni identifiant : décompte et codes d'erreur seulement.
            logger.error("media_cleanup_failed", extra=services.describe_storage_failure(error))
    return report
