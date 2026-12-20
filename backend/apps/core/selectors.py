from django.db.models import QuerySet

from .models import OutboxEvent


def pending_events() -> QuerySet[OutboxEvent]:
    """Événements non publiés, du plus ancien au plus récent."""
    return OutboxEvent.objects.filter(published_at__isnull=True).order_by("created_at", "id")
