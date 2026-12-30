"""Ambassadeurs et inscription assistée (F-03, F-102).

L'ambassadeur n'a aucun pouvoir sur le compte du professionnel : le seul lien est le code que le
professionnel saisit lui-même, connecté avec son propre numéro (voir docs/handoffs/BE-064.md).

Machine d'états d'une commission, UNE seule méthode de transition (`Commission.transition_to`) :

    due -> payée | annulée (états finaux)
"""

from __future__ import annotations

from typing import ClassVar

from django.conf import settings
from django.contrib.gis.db import models as gis_models
from django.db import models
from django.utils import timezone

from .errors import CommissionUnpricedError, InvalidCommissionTransitionError

# Sans 0/O, 1/I/L : le code se dicte et se recopie.
CODE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
CODE_LENGTH = 6


class AmbassadorProfile(models.Model):
    # PROTECT : le compte est anonymisé, jamais supprimé ; les pièces comptables restent.
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="ambassador_profile"
    )
    code = models.CharField(max_length=CODE_LENGTH, unique=True, editable=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(default=timezone.now)

    def __str__(self) -> str:
        return f"Ambassadeur {self.pk}"


class Registration(models.Model):
    """Inscription assistée : une vitrine n'a qu'un ambassadeur, garanti par la base."""

    ambassador = models.ForeignKey(
        AmbassadorProfile, on_delete=models.PROTECT, related_name="registrations"
    )
    shop = models.OneToOneField(
        "shops.Shop", on_delete=models.PROTECT, related_name="ambassador_registration"
    )
    attached_at = models.DateTimeField(default=timezone.now)
    # Badge retiré par l'équipe : l'ambassadeur ne peut plus le poser, seule l'équipe le peut.
    badge_revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["ambassador", "-id"], name="registration_amb_idx")]

    def __str__(self) -> str:
        return f"Inscription {self.pk}"


class CommissionRate(models.Model):
    """Barème : montant d'une commission à partir d'une date. Aucun n'est chargé par migration ;
    les anciens restent (historique)."""

    amount = models.BigIntegerField()  # GNF
    effective_from = models.DateTimeField(unique=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="commissionrate_positive")
        ]

    def __str__(self) -> str:
        return f"Barème {self.pk}"


class Commission(models.Model):
    """Pièce comptable : jamais supprimée, aucune donnée personnelle."""

    class Status(models.TextChoices):
        DUE = "due", "Due"
        PAID = "paid", "Payée"
        CANCELLED = "cancelled", "Annulée"

    TRANSITIONS: ClassVar[dict[str, frozenset[str]]] = {
        Status.DUE: frozenset({Status.PAID, Status.CANCELLED}),
        Status.PAID: frozenset(),
        Status.CANCELLED: frozenset(),
    }

    registration = models.OneToOneField(
        Registration, on_delete=models.PROTECT, related_name="commission"
    )
    # Nul : due sans barème en vigueur, montant en attente. Figé une fois posé.
    amount = models.BigIntegerField(null=True, blank=True)  # GNF
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DUE)
    earned_at = models.DateTimeField()  # vitrine activée et visitée par l'ambassadeur
    paid_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__isnull=True) | models.Q(amount__gt=0),
                name="commission_amount_positive",
            ),
            models.CheckConstraint(
                condition=~models.Q(status="paid") | models.Q(amount__isnull=False),
                name="commission_paid_has_amount",
            ),
        ]

    def __str__(self) -> str:
        return f"Commission {self.pk}"

    def transition_to(self, target: str) -> None:
        """Seul point de changement d'état : refuse tout ce que la table n'autorise pas."""
        if target not in self.TRANSITIONS.get(self.status, frozenset()):
            raise InvalidCommissionTransitionError(
                details={"from": str(self.status), "to": str(target)}
            )
        if target == self.Status.PAID and self.amount is None:
            raise CommissionUnpricedError()
        field = "paid_at" if target == self.Status.PAID else "cancelled_at"
        setattr(self, field, timezone.now())
        self.status = target
        self.save(update_fields=["status", field])


class FieldVisit(models.Model):
    """Visite sur place : qui, quand, et éventuellement où (jamais publié)."""

    shop = models.ForeignKey("shops.Shop", on_delete=models.PROTECT, related_name="field_visits")
    visitor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="field_visits"
    )
    visited_at = models.DateTimeField(default=timezone.now)
    visited_on = models.DateField()  # jour de Conakry (UTC)
    location = gis_models.PointField(srid=4326, null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["shop", "visitor", "visited_on"], name="uniq_field_visit_per_day"
            )
        ]

    def __str__(self) -> str:
        return f"Visite {self.pk}"
