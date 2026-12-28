"""Modèles des notifications, rattachés à l'application `core`."""

from __future__ import annotations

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
