import uuid
from typing import Any, Never

from django.conf import settings
from django.db import models
from django.utils import timezone

from .notifications.models import DeviceToken, Notification

__all__ = [
    "AuditEntry",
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


class AuditQuerySet(models.QuerySet["AuditEntry"]):
    def update(self, **kwargs: Any) -> int:
        raise TypeError("Le journal d'audit ne se modifie pas.")

    def bulk_update(self, objs: Any, fields: Any, *args: Any, **kwargs: Any) -> int:
        raise TypeError("Le journal d'audit ne se modifie pas.")

    def delete(self) -> Never:
        raise TypeError("Le journal d'audit ne se supprime pas.")


class AuditEntry(models.Model):
    """Action d'administration sans trace propre (BE-067), et passage en professionnel à la
    création d'une vitrine (BE-068). Écrite une fois, dans la transaction de
    l'action, par `apps.core.journal.record` ; jamais modifiée ni supprimée. Identifiants et
    valeurs de paramètres seulement : aucune donnée personnelle."""

    class Action(models.TextChoices):
        ACCOUNT_SUSPENDED = "account.suspended", "Compte suspendu"
        ACCOUNT_REACTIVATED = "account.reactivated", "Compte réactivé"
        TEAM_APPOINTED = "team.appointed", "Membre nommé"
        TEAM_ROLE_CHANGED = "team.role_changed", "Rôle interne changé"
        TEAM_REMOVED = "team.removed", "Membre retiré de l'équipe"
        AMBASSADOR_GRANTED = "ambassador.granted", "Ambassadeur nommé"
        AMBASSADOR_CODE_ENABLED = "ambassador.code_enabled", "Code activé"
        AMBASSADOR_CODE_DISABLED = "ambassador.code_disabled", "Code désactivé"
        COMMISSION_RATE_CREATED = "commission_rate.created", "Barème ajouté"
        COMMISSION_PRICED = "commission.priced", "Montant de commission posé"
        COMMISSION_PAID = "commission.paid", "Commission marquée payée"
        COMMISSION_CANCELLED = "commission.cancelled", "Commission annulée"
        FIELD_VERIFICATION_RECORDED = "field_verification.recorded", "Visite de l'équipe"
        FIELD_VERIFICATION_REVOKED = "field_verification.revoked", "Badge retiré"
        BOOST_REFUNDED = "boost.refunded", "Boost marqué remboursé"
        ACCOUNT_CREATED = "account.created", "Compte créé dans l'admin"
        ACCOUNT_EDITED = "account.edited", "Compte modifié dans l'admin"
        ACCOUNT_PASSWORD_SET = "account.password_set", "Mot de passe défini"
        ACCOUNT_ROLE_CHANGED = "account.role_changed", "Rôle public changé"
        ACCOUNT_BECAME_PRO = "account.became_pro", "Devenu professionnel"

    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    action = models.CharField(max_length=40, choices=Action.choices)
    target_type = models.CharField(max_length=20)
    target_id = models.BigIntegerField(null=True, blank=True)
    reason = models.TextField(blank=True, default="", max_length=500)  # lu par l'équipe seule
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    objects = AuditQuerySet.as_manager()

    class Meta:
        indexes = [
            models.Index(fields=["-created_at", "-id"], name="audit_date_idx"),
            models.Index(fields=["target_type", "target_id"], name="audit_target_idx"),
        ]

    def __str__(self) -> str:
        return f"Entrée {self.pk} ({self.action})"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            raise TypeError("Le journal d'audit ne se modifie pas.")
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> Never:
        raise TypeError("Le journal d'audit ne se supprime pas.")
