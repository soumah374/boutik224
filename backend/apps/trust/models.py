"""Transaction : une prestation confirmée entre un client et une vitrine (F-50, F-61).

Aucune donnée personnelle ici : le client n'est qu'une clé étrangère vers son compte (qui est
anonymisé, jamais supprimé). La contestation (BE-033) pourra s'ajouter en table liée, avec la
transition `confirmed -> cancelled` et la date `confirmed_at` pour son délai.
"""

from typing import ClassVar

from django.conf import settings
from django.db import models
from django.utils import timezone

from .errors import InvalidTransactionTransitionError


class Transaction(models.Model):
    class Method(models.TextChoices):
        QR = "qr", "Scan du QR"
        SMS = "sms", "Code SMS"

    class Status(models.TextChoices):
        PENDING = "pending", "En attente"
        CONFIRMED = "confirmed", "Confirmée"
        EXPIRED = "expired", "Expirée"
        CANCELLED = "cancelled", "Annulée"

    TRANSITIONS: ClassVar[dict[str, frozenset[str]]] = {
        Status.PENDING: frozenset({Status.CONFIRMED, Status.EXPIRED}),
        Status.CONFIRMED: frozenset({Status.CANCELLED}),
        Status.EXPIRED: frozenset(),
        Status.CANCELLED: frozenset(),
    }

    # PROTECT : l'historique ne disparaît ni avec la vitrine ni avec le compte.
    shop = models.ForeignKey(
        "shops.Shop", on_delete=models.PROTECT, related_name="transactions", db_index=False
    )
    client = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="transactions",
        db_index=False,
    )
    method = models.CharField(max_length=3, choices=Method.choices)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    day = models.DateField()  # jour de Conakry de la prestation
    created_at = models.DateTimeField(default=timezone.now)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    expired_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["client", "-id"], name="trust_client_recent_idx"),
            models.Index(fields=["shop", "-id"], name="trust_shop_recent_idx"),
        ]
        constraints = [
            # Tous états confondus : une annulation ne libère pas le jour (anti-abus).
            models.UniqueConstraint(
                fields=["client", "shop", "day"], name="trust_one_per_client_shop_day"
            ),
            models.CheckConstraint(
                condition=models.Q(method__in=["qr", "sms"]), name="trust_method_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=["pending", "confirmed", "expired", "cancelled"]),
                name="trust_status_valid",
            ),
            models.CheckConstraint(
                condition=~models.Q(status__in=["confirmed", "cancelled"])
                | models.Q(confirmed_at__isnull=False),
                name="trust_confirmation_dated",
            ),
        ]

    def __str__(self) -> str:
        return f"Transaction {self.pk} ({self.status})"

    def transition_to(self, target: str) -> None:
        """Seul point de changement d'état. Sur une ligne existante, l'appelant la verrouille
        (`select_for_update`) pour que deux transitions ne se croisent pas."""
        if target not in self.TRANSITIONS.get(self.status, frozenset()):
            raise InvalidTransactionTransitionError(
                details={"from": str(self.status), "to": str(target)}
            )
        self.status = target
        dated = f"{target}_at"
        setattr(self, dated, timezone.now())
        self.save(update_fields=["status", dated])
