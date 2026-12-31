"""Programme de fidélité d'une vitrine et cartes de ses clients (F-60).

Un programme (tampons ou points) est actif ou arrêté. Ses conditions sont dans des versions
immuables : les modifier ajoute une version, une carte garde celle sous laquelle elle a commencé.
"""

from datetime import datetime
from typing import Any, ClassVar

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.core import parameters

from .errors import InvalidProgramTransitionError

__all__ = [
    "Card",
    "Credit",
    "InvalidProgramTransitionError",
    "Program",
    "ProgramVersion",
    "Reward",
]

REWARD_MAX_LENGTH = 200
MIN_GOAL = 2
MAX_STAMP_GOAL = 50
MAX_POINT_GOAL = 100_000


class Program(models.Model):
    class Kind(models.TextChoices):
        STAMPS = "stamps", "Tampons"
        POINTS = "points", "Points"

    class Status(models.TextChoices):
        ACTIVE = "active", "Actif"
        STOPPED = "stopped", "Arrêté"

    TRANSITIONS: ClassVar[dict[str, frozenset[str]]] = {
        Status.ACTIVE: frozenset({Status.STOPPED}),
        Status.STOPPED: frozenset(),
    }

    shop = models.ForeignKey(
        "shops.Shop", on_delete=models.PROTECT, related_name="loyalty_programs"
    )
    kind = models.CharField(max_length=6, choices=Kind.choices)
    status = models.CharField(max_length=7, choices=Status.choices, default=Status.ACTIVE)
    created_at = models.DateTimeField(default=timezone.now)
    stopped_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["shop"], condition=Q(status="active"), name="loyalty_one_active_program"
            ),
            models.CheckConstraint(
                condition=Q(kind__in=["stamps", "points"]), name="loyalty_kind_valid"
            ),
            models.CheckConstraint(
                condition=Q(status__in=["active", "stopped"]), name="loyalty_status_valid"
            ),
        ]

    def __str__(self) -> str:
        return f"Programme {self.pk} ({self.status})"

    def transition_to(self, target: str) -> None:
        """Seul point de changement d'état. L'appelant verrouille la ligne."""
        if target not in self.TRANSITIONS.get(self.status, frozenset()):
            raise InvalidProgramTransitionError(
                details={"from": str(self.status), "to": str(target)}
            )
        self.status = target
        self.stopped_at = timezone.now()
        self.save(update_fields=["status", "stopped_at"])


class ProgramVersion(models.Model):
    """Conditions d'un programme. Immuables : seul l'effacement RGPD vide `reward`."""

    program = models.ForeignKey(
        Program, on_delete=models.PROTECT, related_name="versions", db_index=False
    )
    number = models.PositiveIntegerField()
    goal = models.PositiveIntegerField()
    reward = models.CharField(max_length=REWARD_MAX_LENGTH, blank=True)
    points_per_visit = models.PositiveIntegerField()  # 1 pour des tampons
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["program", "number"], name="loyalty_version_number_unique"
            ),
            models.CheckConstraint(
                condition=Q(goal__gte=MIN_GOAL, goal__lte=MAX_POINT_GOAL),
                name="loyalty_goal_bounds",
            ),
            models.CheckConstraint(
                condition=Q(points_per_visit__gte=1, points_per_visit__lt=models.F("goal")),
                name="loyalty_points_below_goal",
            ),
        ]

    def __str__(self) -> str:
        return f"Programme {self.program_id}, version {self.number}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            raise ValueError("Une version de programme est immuable.")
        super().save(*args, **kwargs)


class Card(models.Model):
    """Carte d'un client dans une vitrine. Un client sans compte est désigné par l'empreinte de
    son numéro (`core.crypto.blind_index`), jamais exposée."""

    shop = models.ForeignKey(
        "shops.Shop", on_delete=models.PROTECT, related_name="loyalty_cards", db_index=False
    )
    client = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="loyalty_cards",
    )
    phone_hash = models.CharField(max_length=64, blank=True)
    version = models.ForeignKey(ProgramVersion, on_delete=models.PROTECT, related_name="cards")
    balance = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["shop", "client"],
                condition=Q(client__isnull=False),
                name="loyalty_one_card_per_client",
            ),
            models.UniqueConstraint(
                fields=["shop", "phone_hash"],
                condition=~Q(phone_hash=""),
                name="loyalty_one_card_per_phone",
            ),
            models.CheckConstraint(
                condition=Q(client__isnull=False, phone_hash="")
                | (Q(client__isnull=True) & ~Q(phone_hash="")),
                name="loyalty_card_identity",
            ),
        ]
        indexes = [
            models.Index(
                fields=["phone_hash"], condition=~Q(phone_hash=""), name="loyalty_card_phone_idx"
            )
        ]

    def __str__(self) -> str:
        return f"Carte {self.pk}"


class Credit(models.Model):
    """Ce qu'une prestation confirmée a ajouté à une carte (BE-041). Une prestation crédite une
    seule fois ; son annulation date le retrait, la ligne reste."""

    card = models.ForeignKey(Card, on_delete=models.PROTECT, related_name="credits")
    transaction = models.OneToOneField(
        "trust.Transaction", on_delete=models.PROTECT, related_name="loyalty_credit"
    )
    amount = models.PositiveIntegerField()
    created_at = models.DateTimeField(default=timezone.now)
    withdrawn_at = models.DateTimeField(null=True, blank=True)

    def __str__(self) -> str:
        return f"Crédit {self.pk}"


class Reward(models.Model):
    """Récompense débloquée à l'objectif, sous les conditions de `version` (BE-041).

    Utilisée ou expirée (BE-042), elle retire son coût du solde ; le reste est gardé. Une carte
    n'en porte plusieurs à la fois qu'après une fusion."""

    class Status(models.TextChoices):
        UNLOCKED = "unlocked", "Débloquée"
        USED = "used", "Utilisée"
        EXPIRED = "expired", "Expirée"
        CANCELLED = "cancelled", "Annulée"

    card = models.ForeignKey(Card, on_delete=models.PROTECT, related_name="rewards")
    version = models.ForeignKey(ProgramVersion, on_delete=models.PROTECT, related_name="rewards")
    # Part du solde que la récompense représente, dans l'unité de la carte.
    cost = models.PositiveIntegerField()
    status = models.CharField(max_length=9, choices=Status.choices, default=Status.UNLOCKED)
    unlocked_at = models.DateTimeField(default=timezone.now)
    used_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(
                fields=["unlocked_at"],
                condition=Q(status="unlocked"),
                name="loyalty_reward_expiry_idx",
            )
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["unlocked", "used", "expired", "cancelled"]),
                name="loyalty_reward_status_valid",
            ),
            models.CheckConstraint(
                condition=Q(status="used", used_at__isnull=False)
                | (~Q(status="used") & Q(used_at__isnull=True)),
                name="loyalty_reward_use_dated",
            ),
        ]

    def __str__(self) -> str:
        return f"Récompense {self.pk} ({self.status})"

    def expires_at(self, validity: parameters.Schedule) -> datetime:
        """`validity` : `parameters.schedule(parameters.REWARD_VALIDITY)` ; la durée en vigueur
        au déblocage, qu'aucun changement ne raccourcit."""
        return self.unlocked_at + validity.at(self.unlocked_at)
