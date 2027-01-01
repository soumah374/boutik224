"""Vitrine professionnelle (F-20).

Machine d'états de la vitrine (`Shop.Status`), UNE seule méthode de transition
(`Shop.transition_to`) :

    inscrite -> numéro vérifié -> active <-> suspendue
    (inscrite | numéro vérifié | active | suspendue) -> fermée (état final)

`phone_verified` suppose le téléphone du propriétaire vérifié par OTP ; `active` suppose la
vitrine complète (nom, métier, quartier, au moins une photo disponible). La suspension est une
décision de modération (service `suspend_shop`, pas d'endpoint propriétaire).
"""

from __future__ import annotations

from typing import ClassVar

from django.conf import settings
from django.contrib.gis.db import models as gis_models
from django.contrib.postgres.indexes import GinIndex, OpClass
from django.contrib.postgres.search import SearchVector, SearchVectorField
from django.db import models
from django.utils import timezone

from apps.core.search_text import SEARCH_CONFIG, NameSearch, SearchText

from .errors import InvalidShopTransitionError, ShopIncompleteError
from .qr import SHORT_CODE_LENGTH, unique_short_code

DESCRIPTION_MAX_LENGTH = 500


class Shop(models.Model):
    class Status(models.TextChoices):
        REGISTERED = "registered", "Inscrite"
        PHONE_VERIFIED = "phone_verified", "Numéro vérifié"
        ACTIVE = "active", "Active"
        SUSPENDED = "suspended", "Suspendue"
        CLOSED = "closed", "Fermée"

    TRANSITIONS: ClassVar[dict[str, frozenset[str]]] = {
        Status.REGISTERED: frozenset({Status.PHONE_VERIFIED, Status.CLOSED}),
        Status.PHONE_VERIFIED: frozenset({Status.ACTIVE, Status.CLOSED}),
        Status.ACTIVE: frozenset({Status.SUSPENDED, Status.CLOSED}),
        Status.SUSPENDED: frozenset({Status.ACTIVE, Status.CLOSED}),
        Status.CLOSED: frozenset(),
    }

    # PROTECT : une vitrine (et son historique) ne disparaît jamais avec le compte (anonymisé).
    owner = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="shop"
    )
    name = models.CharField(max_length=100, blank=True)
    # `db_default` : la version précédente de l'API, encore en service pendant un déploiement,
    # insère sans cette colonne.
    # Nom tel qu'on le compare (BE-076) : tenu par le déclencheur de `shops/0011`, jamais écrit
    # par l'application (la valeur en mémoire n'est pas relue après un enregistrement).
    name_key = models.TextField(null=True, editable=False)  # noqa: DJ001
    description = models.TextField(
        max_length=DESCRIPTION_MAX_LENGTH, blank=True, default="", db_default=""
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.REGISTERED)
    trades = models.ManyToManyField("referentials.Trade", blank=True, related_name="shops")
    quartier = models.ForeignKey(
        "referentials.Quartier",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="shops",
    )
    location = gis_models.PointField(geography=False, srid=4326, null=True, blank=True)
    opening_hours = models.JSONField(default=dict, blank=True)
    # Coordonnées PUBLIQUES de l'établissement (distinctes du numéro de connexion), E.164.
    phone = models.CharField(max_length=16, blank=True)
    whatsapp_phone = models.CharField(max_length=16, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)
    activated_at = models.DateTimeField(null=True, blank=True)
    # Badge « vérifié terrain », posé par une visite (module ambassadors).
    field_verified_at = models.DateTimeField(null=True, blank=True)
    # Lieu vérifié, référence pour retirer le badge quand la vitrine déménage. Jamais publié.
    field_verified_location = gis_models.PointField(srid=4326, null=True, blank=True)
    # Lien court public (stable) et version du jeton du QR (la rotation l'incrémente) : voir qr.py.
    short_code = models.CharField(
        max_length=SHORT_CODE_LENGTH, unique=True, default=unique_short_code, editable=False
    )
    qr_version = models.PositiveIntegerField(default=1)
    qr_rotated_at = models.DateTimeField(null=True, blank=True)
    # Note moyenne des avis (nulle sans avis), tenue par le module des avis (BE-034).
    rating_average = models.DecimalField(max_digits=3, decimal_places=2, null=True, blank=True)
    rating_count = models.PositiveIntegerField(default=0, db_default=0)
    search_vector = models.GeneratedField(
        expression=SearchVector(SearchText("name"), config=SEARCH_CONFIG),
        output_field=SearchVectorField(),
        db_persist=True,
    )

    class Meta:
        indexes = [
            models.Index(fields=["status", "quartier"], name="shop_status_quartier_idx"),
            GinIndex(fields=["search_vector"], name="shop_search_idx"),
            # Recherche par nom (BE-076), créé en mode concurrent par `shops/0013`.
            GinIndex(
                OpClass(NameSearch("name_key"), name="gin_trgm_ops"),
                condition=models.Q(status="active"),
                name="shop_name_trgm_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(rating_average__isnull=True, rating_count=0)
                | models.Q(
                    rating_average__isnull=False,
                    rating_average__gte=1,
                    rating_average__lte=5,
                    rating_count__gt=0,
                ),
                name="shop_rating_consistent",
            ),
        ]

    def __str__(self) -> str:
        return f"Vitrine {self.pk}"

    # Champs du compte inutiles à une page publique : ni déchiffrement du numéro, ni secret chargé.
    OWNER_DEFERRED = ("owner__phone", "owner__password", "owner__full_name")

    @property
    def is_public(self) -> bool:
        """Visible de tous : active, et compte du propriétaire non désactivé (BE-024-a).
        `owner` doit être chargé pour ne pas ajouter de requête."""
        return self.status == self.Status.ACTIVE and self.owner.is_active

    def missing_for_activation(self) -> list[str]:
        """Éléments requis pour être active : nom, métier, quartier, au moins une photo dont le
        fichier est disponible."""
        missing = []
        if not self.name.strip():
            missing.append("name")
        if not self.trades.exists():
            missing.append("trades")
        if self.quartier_id is None:
            missing.append("quartier")
        if not self.usable_photos():
            missing.append("photo")
        return missing

    def usable_photos(self) -> list[ShopPhoto]:
        """Photos dont le média est prêt : les seules publiées, et les seules qui comptent."""
        # Import tardif : un module de modèles ne charge pas le service d'un autre module.
        from apps.listings import services as media_services

        photos: list[ShopPhoto] = list(self.photos.all())
        ids = [photo.media_id for photo in photos if photo.media_id is not None]
        states = media_services.media_states(ids)
        ready = {pk for pk, state in states.items() if state == media_services.STATE_READY}
        return [photo for photo in photos if photo.media_id in ready]

    def transition_to(self, target: str) -> None:
        """Unique point de changement d'état : refuse tout ce que le diagramme n'autorise pas."""
        if target not in self.TRANSITIONS.get(self.status, frozenset()):
            raise InvalidShopTransitionError(
                details={"from": self.status, "to": str(target)},
            )
        if target == self.Status.PHONE_VERIFIED and not self.owner.is_phone_verified:
            raise InvalidShopTransitionError(
                "Le numéro du propriétaire n'est pas vérifié.",
                details={"from": self.status, "to": str(target)},
            )
        if target == self.Status.ACTIVE:
            missing = self.missing_for_activation()
            if missing:
                raise ShopIncompleteError(missing)
            self.activated_at = self.activated_at or timezone.now()
        self.status = target
        self.save(update_fields=["status", "activated_at", "updated_at"])


class ShopPhoto(models.Model):
    """Photo de présentation d'une vitrine : un média, sans clé étrangère (frontière de module).

    Son propriétaire et son état sont contrôlés à l'ajout. `media_id` est nul pour les photos
    à clé libre d'avant BE-077, qui ne désignent aucun fichier et ne sont plus publiées.
    """

    shop = models.ForeignKey(Shop, on_delete=models.CASCADE, related_name="photos")
    # Identifiant du média en texte (exposé en `key`, obsolète) ; clé libre avant BE-077.
    storage_key = models.CharField(max_length=200)
    media_id = models.UUIDField(null=True, blank=True)
    position = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["position", "id"]
        constraints = [
            models.UniqueConstraint(fields=["shop", "storage_key"], name="uniq_photo_key_per_shop"),
            models.UniqueConstraint(
                fields=["media_id"],
                condition=models.Q(media_id__isnull=False),
                name="uniq_photo_media",
            ),
        ]

    def __str__(self) -> str:
        return f"Photo {self.pk}"


MAX_REALIZATIONS = 30
CAPTION_MAX_LENGTH = 200


class ShopRealization(models.Model):
    """Réalisation de la galerie (portfolio, F-11) : un média et sa légende.

    Distincte de `ShopPhoto` (photos de présentation, requises pour l'activation). `media_id`
    désigne un `listings.Media` sans clé étrangère (frontière de module) : la ligne du média n'est
    jamais supprimée (état `deleted`), son propriétaire et son état sont contrôlés à l'ajout.
    """

    shop = models.ForeignKey(Shop, on_delete=models.CASCADE, related_name="realizations")
    media_id = models.UUIDField(unique=True)
    caption = models.CharField(max_length=CAPTION_MAX_LENGTH, blank=True)
    position = models.PositiveSmallIntegerField()
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["position", "id"]
        constraints = [
            # Différée : le réordonnancement échange des positions dans une même transaction.
            models.UniqueConstraint(
                fields=["shop", "position"],
                name="uniq_realization_position_per_shop",
                deferrable=models.Deferrable.DEFERRED,
            ),
            # Avec l'unicité ci-dessus : jamais plus de 30 réalisations, garanti par la base.
            models.CheckConstraint(
                condition=models.Q(position__lt=MAX_REALIZATIONS), name="realization_position_max"
            ),
        ]

    def __str__(self) -> str:
        return f"Réalisation {self.pk}"


class ShopDailyStat(models.Model):
    """Visiteurs différents d'une vitrine, par jour et par type (BE-031). Aucun visiteur désigné."""

    class Kind(models.TextChoices):
        VIEW = "view", "Vue"
        CALL = "call", "Clic « Appeler »"
        WHATSAPP = "whatsapp", "Clic « WhatsApp »"

    shop = models.ForeignKey(Shop, on_delete=models.CASCADE, related_name="daily_stats")
    day = models.DateField()  # jour de Conakry (UTC)
    kind = models.CharField(max_length=10, choices=Kind.choices)
    count = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["shop", "day", "kind"], name="uniq_shop_daily_stat")
        ]

    def __str__(self) -> str:
        return f"Fréquentation {self.pk}"
