"""Trace des décisions de modération (F-101)."""

from typing import Any, Never

from django.conf import settings
from django.db import models
from django.utils import timezone


class ModerationAction(models.Model):
    """Une décision de l'équipe et son motif. Écrite une fois, jamais modifiée ni supprimée.

    La cible est désignée par type et identifiant : elle appartient à un autre module."""

    class Target(models.TextChoices):
        REVIEW = "review", "Avis"
        LISTING = "listing", "Annonce"
        SHOP = "shop", "Vitrine"
        DISPUTE = "dispute", "Contestation"

    class Action(models.TextChoices):
        HIDE = "hide", "Masquer"
        SUSPEND = "suspend", "Suspendre"
        RESTORE = "restore", "Rétablir"
        KEEP = "keep", "Garder"
        ACCEPT = "accept", "Accepter"
        REJECT = "reject", "Rejeter"

    class Reason(models.TextChoices):
        """Mêmes motifs que les signalements ; repris dans le message à l'auteur."""

        SPAM = "spam", "Publicité ou contenu répété"
        FAKE = "fake", "Faux ou trompeur"
        OFFENSIVE = "offensive", "Injurieux ou choquant"
        ILLEGAL = "illegal", "Interdit par la loi"
        PRIVACY = "privacy", "Donnée personnelle"
        OTHER = "other", "Autre"

    moderator = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    target = models.CharField(max_length=7, choices=Target.choices)
    target_id = models.BigIntegerField()
    action = models.CharField(max_length=7, choices=Action.choices)
    reason = models.CharField(max_length=9, choices=Reason.choices, blank=True, default="")
    note = models.TextField(max_length=500)  # lue par l'équipe seule
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        indexes = [
            models.Index(fields=["target", "target_id", "-id"], name="moderation_target_idx")
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(target="review", action__in=["hide", "restore", "keep"])
                | models.Q(
                    target__in=["listing", "shop"], action__in=["suspend", "restore", "keep"]
                )
                | models.Q(target="dispute", action__in=["accept", "reject"]),
                name="moderation_action_fits_target",
            ),
            models.CheckConstraint(
                condition=~models.Q(action__in=["hide", "suspend"]) | ~models.Q(reason=""),
                name="moderation_removal_has_reason",
            ),
            models.CheckConstraint(condition=~models.Q(note=""), name="moderation_note_required"),
        ]

    def __str__(self) -> str:
        return f"Décision {self.pk} ({self.action} {self.target})"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            raise TypeError("Une décision de modération ne se modifie pas.")
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> Never:
        raise TypeError("Une décision de modération ne se supprime pas.")
