"""Transaction : une prestation confirmée entre un client et une vitrine (F-50, F-61).

Le numéro du client n'est jamais stocké. Seule son empreinte (`client_phone_hash`) reste sur la
transaction, le temps de l'anti-doublon et du rattachement à son compte. Elle désigne la
personne, avec ou sans compte : un seul passage confirmé par personne, boutique et jour de
confirmation. Le client
est une clé étrangère vers son compte (anonymisé, jamais supprimé), nulle tant qu'il n'en a pas.
La contestation (`Dispute`) porte le délai à partir de `confirmed_at` ; seule sa décision
d'acceptation passe la transaction de `confirmed` à `cancelled`.
"""

from typing import ClassVar
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import models
from django.utils import timezone

from .errors import (
    InvalidDisputeTransitionError,
    InvalidReviewTransitionError,
    InvalidTransactionTransitionError,
)

CONAKRY = ZoneInfo("Africa/Conakry")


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
        null=True,
        blank=True,
    )
    method = models.CharField(max_length=3, choices=Method.choices)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    # Jour de Conakry de la confirmation (tant qu'elle manque : celui de la demande).
    day = models.DateField()
    created_at = models.DateTimeField(default=timezone.now)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    expired_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    # `db_default` : la version précédente de l'API insère sans ces colonnes (déploiement
    # progressif).
    client_phone_hash = models.CharField(max_length=64, blank=True, default="", db_default="")
    # Code de passage en attente : haché, effacé dès que la transaction quitte `pending`.
    code_hash = models.CharField(max_length=64, blank=True, default="", db_default="")
    code_attempts = models.PositiveSmallIntegerField(default=0, db_default=0)
    expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["client", "-id"], name="trust_client_recent_idx"),
            models.Index(fields=["shop", "-id"], name="trust_shop_recent_idx"),
            # Passages d'une période (tableau de bord, BE-060).
            models.Index(
                fields=["shop", "confirmed_at"],
                condition=models.Q(status="confirmed"),
                name="trust_shop_confirmed_idx",
            ),
            models.Index(
                fields=["expires_at"],
                condition=models.Q(status="pending"),
                name="trust_pending_expiry_idx",
            ),
            models.Index(
                fields=["client_phone_hash"],
                condition=~models.Q(client_phone_hash=""),
                name="trust_phone_hash_idx",
            ),
        ]
        constraints = [
            # Une expirée libère le jour ; une annulée non (anti-abus). Les deux index sont
            # partiels : `client` nul (sans compte) et empreinte vide ne s'y heurtent pas.
            models.UniqueConstraint(
                fields=["client", "shop", "day"],
                condition=~models.Q(status="expired"),
                name="trust_one_per_client_shop_day",
            ),
            models.UniqueConstraint(
                fields=["client_phone_hash", "shop", "day"],
                condition=models.Q(status__in=["confirmed", "cancelled"])
                & ~models.Q(client_phone_hash=""),
                name="trust_one_per_phone_shop_day",
            ),
            # Une seule demande de code en attente par numéro et par boutique.
            models.UniqueConstraint(
                fields=["client_phone_hash", "shop"],
                condition=models.Q(status="pending", method="sms")
                & ~models.Q(client_phone_hash=""),
                name="trust_one_pending_sms_per_phone",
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
        dated = f"{target}_at"
        changed = ["status", dated]
        if self.status == self.Status.PENDING:
            self.code_hash, self.code_attempts, self.expires_at = "", 0, None
            changed += ["code_hash", "code_attempts", "expires_at"]
        if target == self.Status.EXPIRED:
            self.client_phone_hash = ""
            changed.append("client_phone_hash")
        self.status = target
        now = timezone.now()
        setattr(self, dated, now)
        if target == self.Status.CONFIRMED:
            # Compte et jour écrits avec l'état : les contraintes les jugent ensemble.
            self.day = timezone.localdate(now, timezone=CONAKRY)
            changed += ["day", "client"]
        self.save(update_fields=changed)


class Dispute(models.Model):
    """Contestation d'une transaction par son client. Une seule, décision définitive."""

    class Status(models.TextChoices):
        OPEN = "open", "Ouverte"
        ACCEPTED = "accepted", "Acceptée"
        REJECTED = "rejected", "Rejetée"

    TRANSITIONS: ClassVar[dict[str, frozenset[str]]] = {
        Status.OPEN: frozenset({Status.ACCEPTED, Status.REJECTED}),
        Status.ACCEPTED: frozenset(),
        Status.REJECTED: frozenset(),
    }

    transaction = models.OneToOneField(
        Transaction, on_delete=models.PROTECT, related_name="dispute"
    )
    # Texte libre du client : lu par la modération seule, effacé avec son compte.
    reason = models.TextField(max_length=500, blank=True)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.OPEN)
    created_at = models.DateTimeField(default=timezone.now)
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        indexes = [
            models.Index(
                fields=["id"], condition=models.Q(status="open"), name="trust_dispute_open_idx"
            )
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status__in=["open", "accepted", "rejected"]),
                name="trust_dispute_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(status="open", decided_at__isnull=True)
                | (~models.Q(status="open") & models.Q(decided_at__isnull=False)),
                name="trust_dispute_decision_dated",
            ),
        ]

    def __str__(self) -> str:
        return f"Contestation {self.pk} ({self.status})"

    def transition_to(self, target: str, *, moderator_id: int) -> None:
        """Seul point de décision ; l'appelant verrouille la ligne."""
        if target not in self.TRANSITIONS.get(self.status, frozenset()):
            raise InvalidDisputeTransitionError(
                details={"from": str(self.status), "to": str(target)}
            )
        self.status = target
        self.decided_at = timezone.now()
        self.decided_by_id = moderator_id
        self.save(update_fields=["status", "decided_at", "decided_by"])


class Review(models.Model):
    """Avis d'un client sur une prestation confirmée (F-50, F-51). L'auteur se lit sur la
    prestation et n'est jamais exposé."""

    class Status(models.TextChoices):
        PUBLISHED = "published", "Publié"
        REPORTED = "reported", "Signalé"
        HIDDEN = "hidden", "Masqué"
        WITHDRAWN = "withdrawn", "Retiré (prestation annulée)"

    TRANSITIONS: ClassVar[dict[str, frozenset[str]]] = {
        Status.PUBLISHED: frozenset({Status.REPORTED, Status.HIDDEN, Status.WITHDRAWN}),
        Status.REPORTED: frozenset({Status.PUBLISHED, Status.HIDDEN, Status.WITHDRAWN}),
        Status.HIDDEN: frozenset({Status.PUBLISHED, Status.WITHDRAWN}),
        Status.WITHDRAWN: frozenset(),
    }
    # Affichés et comptés : un avis signalé le reste jusqu'à la décision.
    VISIBLE = (Status.PUBLISHED, Status.REPORTED)

    transaction = models.OneToOneField(Transaction, on_delete=models.PROTECT, related_name="review")
    # Copie de celle de la prestation, pour lister et compter sans jointure.
    shop = models.ForeignKey(
        "shops.Shop", on_delete=models.PROTECT, related_name="reviews", db_index=False
    )
    rating = models.PositiveSmallIntegerField()
    text = models.TextField(max_length=1000, blank=True, default="")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PUBLISHED)
    created_at = models.DateTimeField(default=timezone.now)
    reply = models.TextField(max_length=1000, blank=True, default="")
    replied_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["shop", "status", "-id"], name="trust_review_shop_idx")]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(rating__gte=1, rating__lte=5), name="trust_review_rating_range"
            )
        ]

    def __str__(self) -> str:
        return f"Avis {self.pk} ({self.status})"

    def transition_to(self, target: str, *, allowed_from: set[str] | None = None) -> None:
        """Seul point de changement d'état ; l'appelant verrouille la ligne. `allowed_from` :
        états de départ admis par l'action demandée."""
        allowed = target in self.TRANSITIONS.get(self.status, frozenset())
        if not allowed or (allowed_from is not None and self.status not in allowed_from):
            raise InvalidReviewTransitionError(
                details={"from": str(self.status), "to": str(target)}
            )
        self.status = target
        self.save(update_fields=["status"])


class Report(models.Model):
    """Signalement d'un contenu public (F-52). La cible est désignée par type et identifiant :
    l'annonce appartient à un autre module."""

    class Target(models.TextChoices):
        REVIEW = "review", "Avis"
        LISTING = "listing", "Annonce"
        SHOP = "shop", "Vitrine"

    class Reason(models.TextChoices):
        SPAM = "spam", "Publicité ou contenu répété"
        FAKE = "fake", "Faux ou trompeur"
        OFFENSIVE = "offensive", "Injurieux ou choquant"
        ILLEGAL = "illegal", "Interdit par la loi"
        PRIVACY = "privacy", "Donnée personnelle"
        OTHER = "other", "Autre"

    class Status(models.TextChoices):
        OPEN = "open", "À traiter"
        UPHELD = "upheld", "Retenu"
        DISMISSED = "dismissed", "Rejeté"
        OBSOLETE = "obsolete", "Sans objet"

    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    target = models.CharField(max_length=7, choices=Target.choices)
    target_id = models.BigIntegerField()
    reason = models.CharField(max_length=9, choices=Reason.choices)
    # Texte libre, lu par la modération seule, effacé avec le compte.
    details = models.TextField(max_length=500, blank=True, default="")
    status = models.CharField(max_length=9, choices=Status.choices, default=Status.OPEN)
    created_at = models.DateTimeField(default=timezone.now)
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        db_index=False,
    )

    class Meta:
        indexes = [
            models.Index(
                fields=["target", "target_id"],
                condition=models.Q(status="open"),
                name="trust_report_open_idx",
            )
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["reporter", "target", "target_id"], name="trust_one_report_per_person"
            ),
            models.CheckConstraint(
                condition=models.Q(status="open", decided_at__isnull=True)
                | (~models.Q(status="open") & models.Q(decided_at__isnull=False)),
                name="trust_report_decision_dated",
            ),
        ]

    def __str__(self) -> str:
        return f"Signalement {self.pk} ({self.status})"
