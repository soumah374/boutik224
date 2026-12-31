"""Commandes de paiement (F-70, F-72) et tarifs.

Machine d'états d'une commande, UNE seule méthode de transition (`PaymentOrder.transition_to`).
Le diagramme UML (États 4.3) n'est pas dans le dépôt : transitions « à valider », voir
docs/handoffs/BE-045.md.

    créée -> en attente -> payée -> service activé -> terminée
    (créée | en attente) -> échouée | expirée
    (payée | service activé | terminée) -> remboursée (état final)
    (échouée | expirée) -> payée : confirmation tardive de l'opérateur, `paid_late` posé

Une commande est une pièce comptable : elle n'est jamais supprimée et ne contient aucune donnée
personnelle (ni numéro mobile money, ni nom).
"""

from __future__ import annotations

from typing import Any, ClassVar, Never

from django.conf import settings
from django.db import models
from django.utils import timezone

from .errors import InvalidOrderTransitionError
from .fields import EncryptedSecretField


class Product(models.TextChoices):
    LISTING_BOOST = "listing_boost", "Boost d'annonce"
    SUBSCRIPTION = "subscription", "Abonnement"  # pas encore vendu (BE-080)
    SMS_CREDITS = "sms_credits", "Crédits SMS"  # pas encore vendu (BE-081)


class Operator(models.TextChoices):
    ORANGE_MONEY = "orange_money", "Orange Money"
    MTN_MOMO = "mtn_momo", "MTN MoMo"


class BoostState(models.TextChoices):
    """Lecture seule, déduite de la commande (BE-048)."""

    WAITING = "waiting", "En attente de l'annonce"
    ACTIVE = "active", "Boost démarré"
    COMPLETED = "completed", "Boost terminé"
    TO_REFUND = "to_refund", "À rembourser"
    REFUNDED = "refunded", "Remboursée"


class AppendOnlyModel(models.Model):
    """Ligne écrite une fois : l'historique ne se réécrit pas."""

    class Meta:
        abstract = True

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            raise TypeError("Une ligne d'historique ne se modifie pas.")
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> Never:
        raise TypeError("Une ligne d'historique ne se supprime pas.")


class Tariff(AppendOnlyModel):
    """Prix d'un produit à partir d'une date. Le tarif en vigueur est le dernier entré en effet ;
    les précédents restent (historique), un retrait est une ligne à part (`TariffWithdrawal`).
    Aucun tarif n'est chargé par migration : la grille se saisit au back-office (BE-065)."""

    product = models.CharField(max_length=20, choices=Product.choices)
    duration_days = models.PositiveSmallIntegerField()
    # Nul : toutes les communes. Un tarif propre à une commune l'emporte.
    commune = models.ForeignKey(
        "referentials.Commune",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="tariffs",
    )
    amount = models.BigIntegerField()  # GNF
    effective_from = models.DateTimeField()
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["product", "duration_days", "commune", "effective_from"],
                name="uniq_tariff_per_instant",
                nulls_distinct=False,
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gt=0, duration_days__gt=0), name="tariff_positive"
            ),
        ]

    def __str__(self) -> str:
        return f"Tarif {self.pk}"


class TariffWithdrawal(AppendOnlyModel):
    """Retrait d'un tarif. Avant sa date d'effet : il n'aura jamais existé. Après : l'offre
    s'arrête à `withdrawn_at`, sans faire revenir le prix précédent."""

    tariff = models.OneToOneField(Tariff, on_delete=models.PROTECT, related_name="withdrawal")
    withdrawn_at = models.DateTimeField(default=timezone.now)

    def __str__(self) -> str:
        return f"Retrait du tarif {self.tariff_id}"


class PaymentOrder(models.Model):
    class Status(models.TextChoices):
        CREATED = "created", "Créée"
        PENDING = "pending", "En attente"
        PAID = "paid", "Payée"
        FAILED = "failed", "Échouée"
        EXPIRED = "expired", "Expirée"
        SERVICE_ACTIVATED = "service_activated", "Service activé"
        COMPLETED = "completed", "Terminée"
        REFUNDED = "refunded", "Remboursée"

    TRANSITIONS: ClassVar[dict[str, frozenset[str]]] = {
        Status.CREATED: frozenset({Status.PENDING, Status.FAILED, Status.EXPIRED}),
        Status.PENDING: frozenset({Status.PAID, Status.FAILED, Status.EXPIRED}),
        Status.PAID: frozenset({Status.SERVICE_ACTIVATED, Status.REFUNDED}),
        Status.FAILED: frozenset({Status.PAID}),
        Status.EXPIRED: frozenset({Status.PAID}),
        Status.SERVICE_ACTIVATED: frozenset({Status.COMPLETED, Status.REFUNDED}),
        Status.COMPLETED: frozenset({Status.REFUNDED}),
        Status.REFUNDED: frozenset(),
    }
    # États atteints par un paiement confirmé.
    PAID_STATES: ClassVar[frozenset[str]] = frozenset(
        {Status.PAID, Status.SERVICE_ACTIVATED, Status.COMPLETED, Status.REFUNDED}
    )
    # États soumis au délai de paiement.
    OPEN_STATES: ClassVar[tuple[str, ...]] = (Status.CREATED, Status.PENDING)

    # PROTECT : le compte est anonymisé, jamais supprimé ; la pièce comptable reste.
    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="payment_orders"
    )
    product = models.CharField(max_length=20, choices=Product.choices)
    # Identifiant de l'objet visé (annonce pour un boost), sans clé étrangère : frontière de module.
    target_id = models.PositiveBigIntegerField(null=True, blank=True)
    commune = models.ForeignKey(  # zone du boost
        "referentials.Commune",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="payment_orders",
    )
    # Montant et durée figés à la création : un changement de tarif ne les touche pas.
    amount = models.BigIntegerField()  # GNF
    duration_days = models.PositiveSmallIntegerField()
    operator = models.CharField(max_length=20, choices=Operator.choices)
    idempotency_key = models.UUIDField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.CREATED)
    # Ce que l'opérateur remet au lancement. La référence d'initiation (`pay_token` chez Orange)
    # sert à interroger : chiffrée, effacée une fois inutile. Les empreintes SHA-256 restent
    # (unicité, reconnaissance du même débit) ; le jeton de notification n'existe qu'ainsi.
    initiation_reference = EncryptedSecretField()
    payment_url = EncryptedSecretField()
    initiation_fingerprint = models.CharField(max_length=64, blank=True)
    notification_fingerprint = models.CharField(max_length=64, blank=True)
    # L'opérateur a accepté la demande (sans page à ouvrir, rien d'autre ne le dirait).
    initiated_at = models.DateTimeField(null=True, blank=True)
    # Prochaine interrogation de secours ; nul tant qu'aucune n'a eu lieu.
    next_check_at = models.DateTimeField(null=True, blank=True)
    provider_reference = models.CharField(max_length=100, blank=True)
    receipt_number = models.CharField(max_length=30, unique=True, null=True, blank=True)
    paid_late = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()
    status_changed_at = models.DateTimeField(default=timezone.now)
    paid_at = models.DateTimeField(null=True, blank=True)
    # Dernier passage de la tâche du boost (BE-048) : les moins récemment vues d'abord.
    boost_checked_at = models.DateTimeField(null=True, blank=True)
    # Nul : paiement + PAYMENT_BOOST_ACTIVATION_DAYS ; repoussée par l'attente d'un autre boost.
    activation_deadline = models.DateTimeField(null=True, blank=True)
    # Boost payé qui ne démarrera pas : à rembourser à la main.
    refund_due_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["buyer", "-id"], name="paymentorder_buyer_idx"),
            models.Index(
                fields=["expires_at"],
                name="paymentorder_due_idx",
                condition=models.Q(status__in=["created", "pending"]),
            ),
            models.Index(
                fields=["next_check_at"],
                name="paymentorder_check_idx",
                condition=models.Q(
                    status__in=["pending", "expired"], initiation_reference__isnull=False
                ),
            ),
            models.Index(
                fields=["boost_checked_at", "id"],
                name="paymentorder_boost_idx",
                condition=models.Q(status__in=["paid", "service_activated"]),
            ),
            models.Index(
                fields=["refund_due_at"],
                name="paymentorder_refund_idx",
                condition=models.Q(status="paid", refund_due_at__isnull=False),
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["buyer", "idempotency_key"], name="uniq_order_idempotency_key"
            ),
            models.UniqueConstraint(
                fields=["operator", "provider_reference"],
                name="uniq_order_provider_reference",
                condition=~models.Q(provider_reference=""),
            ),
            models.UniqueConstraint(
                fields=["operator", "initiation_fingerprint"],
                name="uniq_order_initiation_fingerprint",
                condition=~models.Q(initiation_fingerprint=""),
            ),
            models.UniqueConstraint(
                fields=["operator", "notification_fingerprint"],
                name="uniq_order_notification_fingerprint",
                condition=~models.Q(notification_fingerprint=""),
            ),
            models.CheckConstraint(
                condition=models.Q(
                    status__in=[
                        "created",
                        "pending",
                        "paid",
                        "failed",
                        "expired",
                        "service_activated",
                        "completed",
                        "refunded",
                    ]
                ),
                name="paymentorder_known_status",
            ),
            models.CheckConstraint(
                condition=~models.Q(
                    status__in=["paid", "service_activated", "completed", "refunded"]
                )
                | models.Q(paid_at__isnull=False, receipt_number__isnull=False),
                name="paymentorder_paid_has_receipt",
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gt=0, duration_days__gt=0),
                name="paymentorder_positive",
            ),
            models.CheckConstraint(
                condition=~models.Q(product="listing_boost") | models.Q(target_id__isnull=False),
                name="paymentorder_boost_has_target",
            ),
        ]

    def __str__(self) -> str:
        return f"Commande {self.pk}"

    def is_due(self) -> bool:
        """Délai de paiement dépassé, que la tâche d'expiration soit passée ou non."""
        return self.status in self.OPEN_STATES and timezone.now() >= self.expires_at

    def transition_to(self, target: str) -> None:
        """Seul point de changement d'état : refuse tout ce que la table n'autorise pas."""
        stale = self.is_due() and target in (self.Status.PENDING, self.Status.PAID)
        if stale or target not in self.TRANSITIONS.get(self.status, frozenset()):
            raise InvalidOrderTransitionError(details={"from": str(self.status), "to": str(target)})
        now = timezone.now()
        fields = ["status", "status_changed_at"]
        if target == self.Status.PAID:
            self.paid_late = self.status in (self.Status.EXPIRED, self.Status.FAILED)
            self.paid_at = now
            self.receipt_number = f"REC-{now:%Y}-{self.pk:08d}"
            fields += ["paid_late", "paid_at", "receipt_number"]
        if target in (self.Status.PAID, self.Status.FAILED):  # plus rien à demander
            self.initiation_reference = self.payment_url = ""
            fields += ["initiation_reference", "payment_url"]
        self.status = target
        self.status_changed_at = now
        self.save(update_fields=fields)


class PaymentAnomaly(models.Model):
    """Confirmation refusée alors que de l'argent a pu être débité : à traiter au rapprochement
    (BE-049), jamais à perdre."""

    class Kind(models.TextChoices):
        AMOUNT_MISMATCH = "amount_mismatch", "Montant différent"
        SECOND_PAYMENT = "second_payment", "Second débit sur une commande payée"
        REFERENCE_REUSED = "reference_reused", "Référence d'une autre commande"
        CURRENCY_MISMATCH = "currency_mismatch", "Devise différente"
        UNUSABLE_CONFIRMATION = "unusable_confirmation", "Confirmation inexploitable"

    order = models.ForeignKey(PaymentOrder, on_delete=models.PROTECT, related_name="anomalies")
    kind = models.CharField(max_length=30, choices=Kind.choices)
    provider_reference = models.CharField(max_length=100)
    amount = models.BigIntegerField()
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["order", "kind", "provider_reference", "amount"],
                name="uniq_payment_anomaly",
            )
        ]

    def __str__(self) -> str:
        return f"Anomalie {self.pk}"


class StatementImport(models.Model):
    """Relevé d'un opérateur pour un jour, importé pour le rapprochement (BE-049)."""

    operator = models.CharField(max_length=20, choices=Operator.choices)
    day = models.DateField()
    imported_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["operator", "day"], name="uniq_statement_per_day")
        ]

    def __str__(self) -> str:
        return f"Relevé {self.operator} {self.day}"


class StatementLine(models.Model):
    statement = models.ForeignKey(StatementImport, on_delete=models.CASCADE, related_name="lines")
    reference = models.CharField(max_length=100, db_index=True)
    amount = models.BigIntegerField()  # GNF

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["statement", "reference"], name="uniq_statement_reference"
            )
        ]

    def __str__(self) -> str:
        return f"Ligne {self.pk}"
