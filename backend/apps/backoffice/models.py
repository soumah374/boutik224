"""Traces de l'équipe : modération (F-101), paramétrage (F-103) et référentiels (F-100)."""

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


class SettingChange(models.Model):
    """Un changement de tarif ou de durée, son auteur et son motif (BE-065). Écrit une fois,
    jamais modifié ni supprimé. Les valeurs appliquées vivent dans leur module : `payments.Tariff`
    et `core.DurationChange`."""

    class Kind(models.TextChoices):
        TARIFF_CREATED = "tariff_created", "Tarif saisi"
        TARIFF_WITHDRAWN = "tariff_withdrawn", "Tarif retiré"
        DURATION_CHANGED = "duration_changed", "Durée modifiée"

    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    kind = models.CharField(max_length=16, choices=Kind.choices)
    key = models.CharField(max_length=30, blank=True, default="")  # durée concernée
    tariff_id = models.BigIntegerField(null=True, blank=True)  # tarif concerné
    old_value = models.BigIntegerField(null=True, blank=True)  # GNF ou jours
    new_value = models.BigIntegerField(null=True, blank=True)
    reason = models.TextField(max_length=500)  # lu par l'équipe seule
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        indexes = [models.Index(fields=["kind", "-id"], name="settingchange_kind_idx")]
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(reason=""), name="settingchange_reason_required"
            )
        ]

    def __str__(self) -> str:
        return f"Paramétrage {self.pk} ({self.kind})"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            raise TypeError("Une trace de paramétrage ne se modifie pas.")
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> Never:
        raise TypeError("Une trace de paramétrage ne se supprime pas.")


class ReferentialChange(models.Model):
    """Une écriture d'un référentiel par un administrateur (BE-062), avec l'état avant et après.
    Écrite une fois, jamais modifiée ni supprimée. L'élément est désigné par son type et son
    `code` : il appartient à `referentials` et peut avoir été supprimé."""

    class Kind(models.TextChoices):
        COMMUNE = "commune", "Commune"
        QUARTIER = "quartier", "Quartier"
        CATEGORY = "category", "Catégorie"
        TRADE = "trade", "Métier"

    class Action(models.TextChoices):
        CREATED = "created", "Créé"
        UPDATED = "updated", "Modifié"
        DEACTIVATED = "deactivated", "Désactivé"
        REACTIVATED = "reactivated", "Réactivé"
        DELETED = "deleted", "Supprimé"

    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    kind = models.CharField(max_length=8, choices=Kind.choices)
    action = models.CharField(max_length=11, choices=Action.choices)
    code = models.SlugField(max_length=60, db_index=False)
    before = models.JSONField(null=True, blank=True)  # nul à la création
    after = models.JSONField(null=True, blank=True)  # nul à la suppression
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        indexes = [models.Index(fields=["kind", "code", "-id"], name="refchange_item_idx")]

    def __str__(self) -> str:
        return f"Référentiel {self.pk} ({self.action} {self.kind} {self.code})"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            raise TypeError("Une trace des référentiels ne se modifie pas.")
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> Never:
        raise TypeError("Une trace des référentiels ne se supprime pas.")
