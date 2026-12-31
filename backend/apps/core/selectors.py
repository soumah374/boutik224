from collections.abc import Iterable, Sequence
from datetime import datetime
from typing import Any, cast

from django.db.models import Count, Q, QuerySet

from .models import OutboxEvent, SmsLog
from .periods import Period


def pending_events() -> QuerySet[OutboxEvent]:
    """Événements non publiés, du plus ancien au plus récent."""
    return OutboxEvent.objects.filter(published_at__isnull=True).order_by("created_at", "id")


def events_between(event_type: str, since: datetime, until: datetime) -> QuerySet[OutboxEvent]:
    """Événements d'un type écrits entre deux instants (`until` exclu), publiés ou non. L'outbox
    n'est pas purgée : BE-066 y lit l'historique des publications d'annonces."""
    return OutboxEvent.objects.filter(
        event_type=event_type, created_at__gte=since, created_at__lt=until
    )


def accepted_sms(periods: Sequence[Period]) -> list[dict[str, int]]:
    """Pour chaque période, les SMS qu'un fournisseur a acceptés, par fournisseur : un échec
    déclaré ensuite ne les retire pas, ils ont pu être facturés. En une requête."""
    counts = {
        f"p{index}": Count("pk", filter=Q(created_at__gte=p.start, created_at__lt=p.end))
        for index, p in enumerate(periods)
    }
    rows = cast(
        "Iterable[dict[str, Any]]",
        SmsLog.objects.filter(
            created_at__gte=min(p.start for p in periods),
            created_at__lt=max(p.end for p in periods),
        )
        .exclude(provider="")
        .values("provider")
        .annotate(**counts)
        .order_by("provider"),
    )
    rows = list(rows)
    return [
        {row["provider"]: row[f"p{index}"] for row in rows if row[f"p{index}"]}
        for index in range(len(periods))
    ]
