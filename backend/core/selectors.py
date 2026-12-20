from django.db.models import QuerySet

from .models import OutboxEvent


def pending_events() -> QuerySet[OutboxEvent]:
    """Événements non traités, du plus ancien au plus récent."""
    return OutboxEvent.objects.filter(processed_at__isnull=True).order_by("created_at", "id")
