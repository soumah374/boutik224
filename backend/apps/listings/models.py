"""Médias (F-11, F-21) : images envoyées directement vers le stockage objet.

Machine d'états de `Media`, UNE seule méthode de transition (`Media.transition_to`) :

    en attente (URL présignée émise) -> envoyé (fichier présent et contrôlé) -> prêt (miniatures)
    (en attente | envoyé) -> échec (fichier refusé ou illisible)
    (tout état) -> supprimé (état final : compte anonymisé ou photo inutilisée depuis 7 jours,
        objets effacés du stockage)

`prêt` n'a pas d'autre sortie que `supprimé` ; `échec` aussi, sauf la reprise d'un échec
« storage_error » (panne ou mauvaise configuration du stockage) : échec -> envoyé.
Le modèle ne stocke que des clés d'objets, jamais les fichiers.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import ClassVar

from django.conf import settings
from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVector, SearchVectorField
from django.db import models
from django.db.models.functions import Now
from django.utils import timezone

from apps.core.search_text import SEARCH_CONFIG, SearchText

from .errors import InvalidListingTransitionError, InvalidMediaTransitionError

VARIANT_WIDTHS = (200, 600, 1200)


STORAGE_ERROR = "storage_error"  # raison d'échec : panne ou refus du stockage, jamais le fichier


def _canonical_id(media_id: uuid.UUID | str) -> str:
    value = str(media_id)
    try:
        canonical = str(uuid.UUID(value))
    except ValueError:
        canonical = ""
    # Forme canonique en minuscules exigée : aucun caractère inattendu dans une clé de stockage.
    if not canonical or canonical != value:
        raise ValueError("Média : identifiant invalide.")
    return value


def media_prefix(media_id: uuid.UUID | str) -> str:
    """Préfixe de toutes les tailles d'un média (le `/` final évite les voisins)."""
    return f"media/{_canonical_id(media_id)}/"


def master_prefix(media_id: uuid.UUID | str) -> str:
    """Préfixe exact de la copie maîtresse (identifiant de longueur fixe : aucun voisin)."""
    return f"masters/{_canonical_id(media_id)}"


def variant_key(media_id: uuid.UUID | str, width: int) -> str:
    return f"{media_prefix(media_id)}{width}.webp"


def master_key(media_id: uuid.UUID | str) -> str:
    """Copie maîtresse privée : hors du préfixe `media/` (seul lisible anonymement)."""
    return f"{master_prefix(media_id)}.webp"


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
        # Échec -> envoyé : reprise d'un échec « storage_error » seulement (voir transition_to).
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
    # Posé une fois les objets du média supprimé (RGPD) effacés ; nul = purge à (re)faire.
    purged_at = models.DateTimeField(null=True, blank=True)
    # Début d'inutilisation constaté par le nettoyage ; effacé à chaque rattachement (BE-021-d).
    unused_since = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=["owner", "-created_at"], name="media_owner_created_idx"),
            models.Index(
                fields=["unused_since"],
                condition=models.Q(purged_at__isnull=True, unused_since__isnull=False),
                name="media_to_clean_idx",
            ),
        ]

    def __str__(self) -> str:
        return f"Média {self.pk}"

    def transition_to(self, target: str) -> None:
        """Seul point de changement d'état ; refuse toute transition non prévue."""
        allowed = target in self.TRANSITIONS.get(self.status, frozenset())
        if (
            self.status == self.Status.FAILED
            and target == self.Status.UPLOADED
            and self.failure_reason != STORAGE_ERROR
        ):
            allowed = False  # un refus de fichier ne se rouvre jamais
        if not allowed:
            raise InvalidMediaTransitionError(
                details={"from": self.status, "to": target},
            )
        self.status = target
        self.save(update_fields=["status", "updated_at"])


MAX_LISTING_PHOTOS = 5
TITLE_MAX_LENGTH = 100
DESCRIPTION_MAX_LENGTH = 2000
MIN_PRICE_GNF = 1
MAX_PRICE_GNF = 10_000_000_000
MAX_STOCK = 1_000_000


class Actor:
    """Qui demande un changement d'état d'une annonce."""

    OWNER = "owner"
    STAFF = "staff"
    SYSTEM = "system"


class Listing(models.Model):
    """Annonce d'un produit ou d'un service (F-20).

    Machine d'états (États 4.1), UNE seule méthode de transition (`Listing.transition_to`), qui
    contrôle aussi qui agit. Publique seulement `published` ou `boosted`, vitrine active.
    `archived` est final. Une annonce supprimée est archivée, vidée et porte `deleted_at` :
    la ligne reste pour les modules qui la référencent.
    """

    class Kind(models.TextChoices):
        PRODUCT = "product", "Produit"
        SERVICE = "service", "Service"

    class Status(models.TextChoices):
        DRAFT = "draft", "Brouillon"
        PROCESSING = "processing", "En traitement"
        PUBLISHED = "published", "Publiée"
        BOOSTED = "boosted", "Boostée"
        SUSPENDED = "suspended", "Suspendue"
        SOLD = "sold", "Vendue"
        EXPIRED = "expired", "Expirée"
        ARCHIVED = "archived", "Archivée"

    class PublicationError(models.TextChoices):
        NONE = "", "Aucune"
        MEDIA_FAILED = "media_failed", "Photo refusée ou indisponible"
        MEDIA_TIMEOUT = "media_timeout", "Traitement des photos trop long"
        SHOP_NOT_ACTIVE = "shop_not_active", "Vitrine non active à la fin du traitement"
        NOT_PROFESSIONAL = "not_professional", "Compte non professionnel à la fin du traitement"

    _O, _S, _Y = Actor.OWNER, Actor.STAFF, Actor.SYSTEM
    # (origine) -> cible -> acteurs autorisés. Tout le reste est refusé.
    TRANSITIONS: ClassVar[dict[str, dict[str, frozenset[str]]]] = {
        Status.DRAFT: {
            Status.PROCESSING: frozenset({_O}),
            Status.ARCHIVED: frozenset({_O, _Y}),
        },
        Status.PROCESSING: {
            Status.PUBLISHED: frozenset({_Y}),
            Status.DRAFT: frozenset({_O, _Y}),
            Status.ARCHIVED: frozenset({_O, _Y}),
        },
        Status.PUBLISHED: {
            Status.BOOSTED: frozenset({_Y}),
            Status.SUSPENDED: frozenset({_S}),
            Status.SOLD: frozenset({_O}),
            Status.EXPIRED: frozenset({_Y}),
            Status.ARCHIVED: frozenset({_O, _Y}),
        },
        Status.BOOSTED: {
            Status.PUBLISHED: frozenset({_Y}),
            Status.SUSPENDED: frozenset({_S}),
            Status.SOLD: frozenset({_O}),
            Status.EXPIRED: frozenset({_Y}),
            Status.ARCHIVED: frozenset({_O, _Y}),
        },
        Status.SUSPENDED: {
            Status.PUBLISHED: frozenset({_S}),
            Status.ARCHIVED: frozenset({_O, _Y}),
        },
        Status.SOLD: {
            Status.PROCESSING: frozenset({_O}),
            Status.ARCHIVED: frozenset({_O, _Y}),
        },
        Status.EXPIRED: {
            Status.PROCESSING: frozenset({_O}),
            Status.ARCHIVED: frozenset({_O, _Y}),
        },
        Status.ARCHIVED: {},
    }
    del _O, _S, _Y

    # Référence à un autre module par son nom : aucun import de modèle.
    shop = models.ForeignKey("shops.Shop", on_delete=models.PROTECT, related_name="listings")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    title = models.CharField(max_length=TITLE_MAX_LENGTH, blank=True)
    description = models.TextField(max_length=DESCRIPTION_MAX_LENGTH, blank=True)
    # GNF entiers ; nul = « sur devis » (services seulement).
    price = models.BigIntegerField(null=True, blank=True)
    category = models.ForeignKey(
        "referentials.Category",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="listings",
    )
    stock = models.PositiveIntegerField(null=True, blank=True)  # nul = non suivi
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    publication_error = models.CharField(
        max_length=20, choices=PublicationError.choices, blank=True
    )
    status_changed_at = models.DateTimeField(default=timezone.now)
    published_at = models.DateTimeField(null=True, blank=True)  # dernière publication
    # Dernière mise à jour du propriétaire (ou publication aboutie) : départ du délai
    # d'expiration (BE-025). `updated_at` bouge aussi avec la modération et les écritures
    # techniques.
    # `db_default` : la version précédente de l'API, encore en service pendant un déploiement,
    # crée des annonces sans cette colonne.
    refreshed_at = models.DateTimeField(default=timezone.now, db_default=Now())
    deleted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)
    # Mise en avant payante (BE-048) : en tête des recherches de cette commune jusqu'à la date.
    boosted_until = models.DateTimeField(null=True, blank=True)
    boost_commune = models.ForeignKey(
        "referentials.Commune",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="boosted_listings",
    )
    # Compteur du boost arrêté (suspension, vitrine masquée) depuis cette date.
    boost_paused_at = models.DateTimeField(null=True, blank=True)
    search_vector = models.GeneratedField(
        expression=SearchVector(
            SearchText("title"), SearchText("description"), config=SEARCH_CONFIG
        ),
        output_field=SearchVectorField(),
        db_persist=True,
    )

    class Meta:
        indexes = [
            GinIndex(fields=["search_vector"], name="listing_search_idx"),
            models.Index(fields=["shop", "-id"], name="listing_shop_recent_idx"),
            models.Index(
                fields=["status_changed_at"],
                name="listing_processing_idx",
                condition=models.Q(status="processing"),
            ),
            models.Index(
                fields=["refreshed_at"],
                name="listing_expiry_due_idx",
                condition=models.Q(status__in=["published", "boosted"]),
            ),
            models.Index(
                fields=["status_changed_at"],
                name="listing_archive_due_idx",
                condition=models.Q(status="expired"),
            ),
            models.Index(
                fields=["boosted_until"],
                name="listing_boost_end_idx",
                condition=models.Q(boosted_until__isnull=False),
            ),
            models.Index(
                fields=["boost_paused_at"],
                name="listing_boost_paused_idx",
                condition=models.Q(boost_paused_at__isnull=False),
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(price__isnull=True)
                | models.Q(price__gte=MIN_PRICE_GNF, price__lte=MAX_PRICE_GNF),
                name="listing_price_range",
            ),
            models.CheckConstraint(
                condition=models.Q(price__isnull=False) | models.Q(kind="service"),
                name="listing_product_has_price",
            ),
            models.CheckConstraint(
                condition=models.Q(stock__isnull=True) | models.Q(kind="product"),
                name="listing_stock_is_for_products",
            ),
            models.CheckConstraint(
                condition=models.Q(boosted_until__isnull=True, boost_commune__isnull=True)
                | models.Q(boosted_until__isnull=False, boost_commune__isnull=False),
                name="listing_boost_date_and_zone",
            ),
        ]

    def __str__(self) -> str:
        return f"Annonce {self.pk}"

    @classmethod
    def erase_many(cls, listing_ids: Sequence[int], actor: str) -> None:
        """Retrait définitif groupé, en une requête, selon la même table que `transition_to` :
        archivées, texte effacé, `deleted_at` posé. À appeler avec les lignes verrouillées.

        `status_changed_at` ne bouge pas pour une annonce déjà archivée. Les photos restent à
        retirer par l'appelant.
        """
        allowed = [cls.Status.ARCHIVED] + [
            source
            for source, targets in cls.TRANSITIONS.items()
            if actor in targets.get(cls.Status.ARCHIVED, frozenset())
        ]
        now = timezone.now()
        cls.objects.filter(pk__in=listing_ids, status__in=allowed).update(
            status=cls.Status.ARCHIVED,
            status_changed_at=models.Case(
                models.When(status=cls.Status.ARCHIVED, then=models.F("status_changed_at")),
                default=models.Value(now),
            ),
            title="",
            description="",
            publication_error="",
            boosted_until=None,
            boost_commune=None,
            boost_paused_at=None,
            deleted_at=now,
            updated_at=now,
        )

    def transition_to(self, target: str, actor: str) -> None:
        """Seul point de changement d'état : refuse tout ce que la table n'autorise pas."""
        if actor not in self.TRANSITIONS.get(self.status, {}).get(target, frozenset()):
            raise InvalidListingTransitionError(
                details={"from": str(self.status), "to": str(target)}
            )
        # Une publication est l'aboutissement du traitement (pas un rétablissement ni une fin
        # de boost).
        newly_published = self.status == self.Status.PROCESSING and target == self.Status.PUBLISHED
        self.status = target
        self.status_changed_at = timezone.now()
        fields = ["status", "status_changed_at", "updated_at"]
        if newly_published:
            self.published_at = self.refreshed_at = self.status_changed_at
            fields += ["published_at", "refreshed_at"]
        self.save(update_fields=fields)


class ListingPhoto(models.Model):
    """Photo d'une annonce : un média (sans clé étrangère, comme la galerie) et son rang."""

    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="photos")
    media_id = models.UUIDField()
    position = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["position"]
        indexes = [models.Index(fields=["media_id"], name="listingphoto_media_idx")]
        constraints = [
            # Avec la borne du rang : jamais plus de 5 photos, garanti par la base.
            models.UniqueConstraint(
                fields=["listing", "position"], name="uniq_listing_photo_position"
            ),
            models.UniqueConstraint(
                fields=["listing", "media_id"], name="uniq_listing_photo_media"
            ),
            models.CheckConstraint(
                condition=models.Q(position__lt=MAX_LISTING_PHOTOS),
                name="listing_photo_position_max",
            ),
        ]

    def __str__(self) -> str:
        return f"Photo d'annonce {self.pk}"
