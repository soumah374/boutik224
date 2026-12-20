import uuid

from django.db import models


class OutboxEvent(models.Model):
    """Événement à publier de façon asynchrone, écrit dans la transaction métier."""

    uid = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)  # id d'événement
    event_type = models.CharField(max_length=100)
    payload = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    published_at = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    last_error = models.CharField(max_length=500, blank=True, default="")

    class Meta:
        indexes = [
            models.Index(
                fields=["created_at"],
                name="outbox_pending_idx",
                condition=models.Q(published_at__isnull=True),
            )
        ]

    def __str__(self) -> str:
        return f"{self.event_type} #{self.pk}"


class ProcessedEvent(models.Model):
    """Registre des événements déjà traités, par consommateur (idempotence)."""

    event_id = models.UUIDField()
    consumer = models.CharField(max_length=150)
    processed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["event_id", "consumer"], name="processed_event_unique_per_consumer"
            )
        ]

    def __str__(self) -> str:
        return f"{self.consumer}:{self.event_id}"
