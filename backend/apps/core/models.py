import uuid
from typing import Any, Never

from django.db import models
from django.utils import timezone

from .notifications.models import DeviceToken, Notification

__all__ = [
    "DeviceToken",
    "DurationChange",
    "FailedEvent",
    "Notification",
    "OutboxEvent",
    "ProcessedEvent",
    "SmsLog",
]


class OutboxEvent(models.Model):
    """Événement à publier de façon asynchrone, écrit dans la transaction métier.

    Aucune purge aujourd'hui. Le tableau de bord administrateur (BE-066) y lit l'historique des
    publications : une future purge devra garder `listing.published` au moins 270 jours (trois
    périodes de 90 jours), ou le recopier ailleurs.
    """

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
            ),
            models.Index(fields=["event_type", "created_at"], name="outbox_type_created_idx"),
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


class FailedEvent(models.Model):
    """Suivi des handlers en échec : reprise en cours, échec définitif (rejouable) ou résolu.

    Une ligne par (événement, consommateur). Le payload est conservé pour pouvoir rejouer
    sans dépendre de l'outbox (qui sera purgée) ; il ne contient jamais de donnée personnelle.
    """

    class Status(models.TextChoices):
        RETRYING = "retrying", "Reprise en cours"
        FAILED = "failed", "Échec définitif"
        RESOLVED = "resolved", "Résolu"

    event_id = models.UUIDField()
    event_type = models.CharField(max_length=100)
    consumer = models.CharField(max_length=150)
    payload = models.JSONField(default=dict)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.RETRYING)
    attempts = models.PositiveSmallIntegerField(default=0)
    # Livraisons interrompues par la perte du processus (série d'essais en cours).
    lost_deliveries = models.PositiveSmallIntegerField(default=0)
    last_error = models.CharField(max_length=500, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["event_id", "consumer"], name="failed_event_unique_per_consumer"
            )
        ]
        indexes = [models.Index(fields=["status", "updated_at"], name="failedevent_status_idx")]

    def __str__(self) -> str:
        return f"{self.consumer}:{self.event_id} ({self.status})"


class SmsLog(models.Model):
    """Journal des envois de SMS : jamais le texte, le code OTP ni le numéro en clair."""

    STATUS_CHOICES = [
        ("queued", "En file"),
        ("sent", "Envoyé"),
        ("delivered", "Remis"),
        ("failed", "Échec"),
        ("unknown", "Inconnu"),
    ]

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    purpose = models.CharField(max_length=32)
    provider = models.CharField(max_length=50, blank=True, default="")  # fournisseur ayant accepté
    provider_message_id = models.CharField(max_length=128, blank=True, default="")
    status = models.CharField(max_length=16, choices=STATUS_CHOICES)
    recipient_hash = models.CharField(max_length=64, db_index=True)  # blind_index du numéro E.164
    recipient_hint = models.CharField(max_length=8, blank=True, default="")  # « **56 »
    attempts = models.JSONField(
        default=list
    )  # [{provider, outcome, http_status, duration_ms, error_type}]
    error_type = models.CharField(max_length=64, blank=True, default="")
    status_checked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["status", "created_at"], name="smslog_status_created_idx")]

    def __str__(self) -> str:
        return f"{self.purpose} {self.status} #{self.pk}"


class DurationChange(models.Model):
    """Valeur d'une durée métier à partir d'une date (BE-065, voir `core.parameters`). Écrite une
    fois, jamais modifiée ni supprimée. Qui et pourquoi : `backoffice.SettingChange`."""

    key = models.CharField(max_length=30)
    days = models.PositiveIntegerField()
    previous_days = models.PositiveIntegerField()
    effective_from = models.DateTimeField(default=timezone.now)

    class Meta:
        indexes = [models.Index(fields=["key", "effective_from"], name="durationchange_key_idx")]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(days__gt=0, previous_days__gt=0), name="durationchange_positive"
            )
        ]

    def __str__(self) -> str:
        return f"{self.key} : {self.days} j"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            raise TypeError("Une ligne d'historique ne se modifie pas.")
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> Never:
        raise TypeError("Une ligne d'historique ne se supprime pas.")
