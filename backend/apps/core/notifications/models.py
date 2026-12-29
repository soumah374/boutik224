"""Modèles des notifications, rattachés à l'application `core`."""

from __future__ import annotations

from typing import ClassVar

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.core.fields import EncryptedTextField


class DeviceToken(models.Model):
    """Jeton FCM d'un appareil connecté : chiffré au repos, jamais journalisé.

    `token_hash` rend le jeton unique : il appartient au dernier compte qui l'enregistre.
    `device_pk` désigne la session (`accounts.Device`) sans importer son modèle ; la ligne est
    supprimée à la déconnexion, à la révocation et à la suppression du compte.
    """

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    device_pk = models.PositiveBigIntegerField()
    token = EncryptedTextField()
    token_hash = models.CharField(max_length=64, unique=True)
    registered_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["device_pk"], name="devicetoken_one_per_device"),
        ]

    def __str__(self) -> str:
        return f"Jeton push {self.pk}"


class NotificationTransitionError(Exception):
    """Changement d'état non prévu d'une notification."""


class Notification(models.Model):
    """Une notification demandée à un compte : son suivi d'envoi, sans contenu ni numéro.

    `context` (paramètres du modèle : compteurs, identifiants) est vidé à l'état final.
    `next_attempt_at` : prochain essai en attente, fin du bail pendant un envoi.
    `channel` accueillera `whatsapp` (BE-090).
    """

    class State(models.TextChoices):
        PENDING = "pending", "En attente"
        SENDING = "sending", "Envoi en cours"
        SENT = "sent", "Envoyée"
        FAILED = "failed", "Échec"
        SKIPPED = "skipped", "Non envoyée"

    class Channel(models.TextChoices):
        PUSH = "push", "Push"
        SMS = "sms", "SMS"

    TRANSITIONS: ClassVar[dict[str, frozenset[str]]] = {
        State.PENDING: frozenset({State.SENDING}),
        State.SENDING: frozenset({State.PENDING, State.SENT, State.FAILED, State.SKIPPED}),
    }

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    template = models.CharField(max_length=50)
    category = models.CharField(max_length=10)
    dedup_key = models.CharField(max_length=150)
    context = models.JSONField(default=dict, blank=True)
    channel = models.CharField(max_length=10, choices=Channel.choices, blank=True, default="")
    state = models.CharField(max_length=10, choices=State.choices, default=State.PENDING)
    reason = models.CharField(max_length=30, blank=True, default="")
    attempts = models.PositiveSmallIntegerField(default=0)
    next_attempt_at = models.DateTimeField(default=timezone.now)
    created_at = models.DateTimeField(default=timezone.now)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "dedup_key"], name="notification_once_per_user_and_key"
            )
        ]
        indexes = [
            models.Index(
                fields=["next_attempt_at"],
                name="notification_open_idx",
                condition=models.Q(state__in=["pending", "sending"]),
            ),
            models.Index(fields=["created_at"], name="notification_created_idx"),
        ]

    def __str__(self) -> str:
        return f"Notification {self.pk} ({self.state})"

    def transition_to(self, target: str) -> None:
        """Seul point de changement d'état (sans enregistrer)."""
        if target not in self.TRANSITIONS.get(self.state, frozenset()):
            raise NotificationTransitionError(f"{self.state} -> {target}")
        self.state = target
