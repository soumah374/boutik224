"""Médias (F-11, F-21) : images envoyées directement vers le stockage objet.

Machine d'états de `Media`, UNE seule méthode de transition (`Media.transition_to`) :

    en attente (URL présignée émise) -> envoyé (fichier présent et contrôlé) -> prêt (miniatures)
    (en attente | envoyé) -> échec (fichier refusé ou illisible)
    (tout état) -> supprimé (état final : compte anonymisé, objets effacés du stockage)

`prêt` n'a pas d'autre sortie que `supprimé` ; `échec` aussi, sauf la reprise d'un échec
« storage_error » (panne ou mauvaise configuration du stockage) : échec -> envoyé.
Le modèle ne stocke que des clés d'objets, jamais les fichiers.
"""

from __future__ import annotations

import uuid
from typing import ClassVar

from django.conf import settings
from django.db import models
from django.utils import timezone

from .errors import InvalidMediaTransitionError

VARIANT_WIDTHS = (200, 600, 1200)


def variant_key(media_id: uuid.UUID | str, width: int) -> str:
    return f"media/{media_id}/{width}.webp"


def media_prefix(media_id: uuid.UUID | str) -> str:
    return ""


def master_prefix(media_id: uuid.UUID | str) -> str:
    return ""


def master_key(media_id: uuid.UUID | str) -> str:
    """Copie maîtresse privée : hors du préfixe `media/` (seul lisible anonymement)."""
    return f"masters/{media_id}.webp"


class Media(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "En attente d'envoi"
        UPLOADED = "uploaded", "Envoyé"
        READY = "ready", "Prêt"
        FAILED = "failed", "Échec"
        DELETED = "deleted", "Supprimé"

    TRANSITIONS: ClassVar[dict[str, frozenset[str]]] = {
        Status.PENDING: frozenset({Status.UPLOADED, Status.FAILED, Status.DELETED}),
        Status.UPLOADED: frozenset({Status.READY, Status.FAILED, Status.DELETED}),
        Status.READY: frozenset({Status.DELETED}),
        # Échec -> envoyé : reprise d'un échec « storage_error » seulement (vérifié par le service).
        Status.FAILED: frozenset({Status.UPLOADED, Status.DELETED}),
        Status.DELETED: frozenset(),
    }

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # PROTECT : un compte anonymisé ne fait jamais disparaître ses médias en cascade.
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="media"
    )
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    content_type = models.CharField(max_length=20)
    declared_size = models.PositiveIntegerField()
    original_key = models.CharField(max_length=200, blank=True)
    width = models.PositiveIntegerField(null=True, blank=True)
    height = models.PositiveIntegerField(null=True, blank=True)
    failure_reason = models.CharField(max_length=30, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=["owner", "-created_at"], name="media_owner_created_idx")]

    def __str__(self) -> str:
        return f"Média {self.pk}"

    def transition_to(self, target: str) -> None:
        """Seul point de changement d'état ; refuse toute transition non prévue."""
        if target not in self.TRANSITIONS.get(self.status, frozenset()):
            raise InvalidMediaTransitionError(
                details={"from": self.status, "to": target},
            )
        self.status = target
        self.save(update_fields=["status", "updated_at"])
