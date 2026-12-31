"""Sérialiseurs des annonces : écriture stricte, lecture compacte."""

from __future__ import annotations

from datetime import datetime
from typing import Any, cast

from django.utils import timezone
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.core.api.fields import (
    PlainTextField,
    StrictCharField,
    StrictFieldsMixin,
    StrictIntegerField,
)
from apps.core.api.thumbnails import ThumbnailSerializer
from apps.referentials import selectors as ref_selectors
from apps.shops import services as shop_services

from .. import boost_services
from .. import services as media_services
from ..lifecycle_rules import lifecycle_rules
from ..lifecycle_services import lifecycle_dates
from ..models import (
    DESCRIPTION_MAX_LENGTH,
    MAX_PRICE_GNF,
    MAX_STOCK,
    MIN_PRICE_GNF,
    TITLE_MAX_LENGTH,
    Listing,
)


class ListingUpdateSerializer(StrictFieldsMixin, serializers.Serializer):
    """PATCH : champs absents inchangés. Le type (`kind`) et l'état ne se modifient pas."""

    title = PlainTextField(
        max_length=TITLE_MAX_LENGTH,
        help_text="Texte brut ; les numéros de téléphone sont masqués.",
    )
    description = PlainTextField(
        max_length=DESCRIPTION_MAX_LENGTH,
        allow_blank=True,
        required=False,
        help_text="Texte brut sur plusieurs lignes ; les numéros de téléphone sont masqués.",
    )
    price = StrictIntegerField(
        min_value=MIN_PRICE_GNF,
        max_value=MAX_PRICE_GNF,
        required=False,
        allow_null=True,
        help_text="Prix en GNF, entier. `null` = sur devis (services seulement).",
    )
    category = StrictCharField(
        max_length=60,
        required=False,
        allow_null=True,
        help_text="Code (`GET /api/v1/ref/categories/`). Obligatoire pour un produit.",
    )
    stock = StrictIntegerField(
        min_value=0,
        max_value=MAX_STOCK,
        required=False,
        allow_null=True,
        help_text="Produits seulement ; `null` = stock non suivi.",
    )

    photos = serializers.ListField(
        child=serializers.UUIDField(),
        required=False,
        max_length=20,
        help_text=(
            "Identifiants de médias du propriétaire, dans l'ordre d'affichage (5 au plus). La "
            "liste remplace les photos ; absente : inchangées."
        ),
    )

    def validate_category(self, code: str | None) -> Any:
        if code is None:
            return None
        listing = self.context.get("listing")
        current = None if listing is None else listing.category
        if current is not None and current.code == code:
            return current  # désactivée ou non, l'annonce peut la garder
        category = ref_selectors.active_category(code)
        if category is None:
            raise serializers.ValidationError("Catégorie inconnue ou inactive.")
        return category


class ListingCreateSerializer(ListingUpdateSerializer):
    kind = serializers.ChoiceField(choices=Listing.Kind.choices)


class MyListingsQuerySerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Listing.Status.choices, required=False)


class ListingRefSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()


class ListingShopSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    quartier = ListingRefSerializer(allow_null=True)
    commune = ListingRefSerializer(allow_null=True)
    trades = serializers.ListField(child=serializers.CharField())


class ListingImagesSerializer(serializers.Serializer):
    def get_fields(self) -> dict[str, serializers.Field]:
        # Les noms (largeurs maximales) ne sont pas des identifiants Python.
        return {width: ThumbnailSerializer(required=False) for width in ("200", "600", "1200")}


class ListingPhotoSerializer(serializers.Serializer):
    media_id = serializers.UUIDField()
    position = serializers.IntegerField()
    status = serializers.ChoiceField(choices=["uploaded", "ready", "failed", "deleted"])
    images = ListingImagesSerializer(help_text="Vide tant que `status` != `ready`.")


class ListingBoostSerializer(serializers.Serializer):
    commune = ListingRefSerializer(help_text="Zone du boost.")
    ends_at = serializers.DateTimeField(
        allow_null=True, help_text="Fin prévue ; `null` tant que le compteur est arrêté."
    )
    paused = serializers.BooleanField(
        help_text="Compteur arrêté : annonce suspendue ou vitrine masquée."
    )
    remaining_seconds = serializers.IntegerField(
        allow_null=True, help_text="Temps rendu à la reprise ; `null` si le compteur tourne."
    )


class ListingSerializer(serializers.ModelSerializer):
    """Une annonce. `publication_error` explique un retour en brouillon."""

    # `context` : vitrines, états et miniatures des médias, lus en une fois.

    shop = serializers.SerializerMethodField()
    category = ListingRefSerializer(allow_null=True)
    publication_error = serializers.SerializerMethodField()
    photos = serializers.SerializerMethodField()
    expires_at = serializers.SerializerMethodField(
        help_text=(
            "Propriétaire seul. Annonce `published` ou `boosted` : date à partir de laquelle elle "
            "expire sans mise à jour (modification ou remise en vente). `null` sinon, et tant que "
            "la vitrine n'est pas active."
        )
    )
    archives_at = serializers.SerializerMethodField(
        help_text=(
            "Propriétaire seul. Annonce `expired` : date à partir de laquelle elle est archivée "
            "(définitif) si elle n'est pas remise en vente. `null` sinon."
        )
    )

    def to_representation(self, instance: Listing) -> dict[str, Any]:
        data = super().to_representation(instance)
        # Boost fini mais pas encore balayé : jamais présenté comme sponsorisé.
        ended = instance.boosted_until is not None and boost_services.end_of(instance) is None
        if instance.status == Listing.Status.BOOSTED and ended:
            data["status"] = Listing.Status.PUBLISHED.value
        return data

    boost = serializers.SerializerMethodField(
        help_text=(
            "Propriétaire seul. Boost payé en cours, y compris d'une annonce vendue (il reprend "
            "si elle est remise en vente avant `ends_at`). `null` sinon."
        )
    )

    class Meta:
        model = Listing
        fields = [
            "id",
            "shop",
            "kind",
            "title",
            "description",
            "price",
            "category",
            "stock",
            "status",
            "publication_error",
            "photos",
            "published_at",
            "expires_at",
            "archives_at",
            "boost",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def _owner_dates(self, obj: Listing) -> tuple[datetime | None, datetime | None]:
        if obj.shop.owner_id != self.context["viewer_id"]:
            return None, None
        context = cast(dict[str, Any], self.context)
        if "lifecycle_rules" not in context:  # une lecture pour toute la liste
            context["lifecycle_rules"] = lifecycle_rules()
        return lifecycle_dates(obj, self.context["lifecycle_rules"])

    @extend_schema_field(serializers.DateTimeField(allow_null=True))
    def get_expires_at(self, obj: Listing) -> str | None:
        date = self._owner_dates(obj)[0]
        return None if date is None else serializers.DateTimeField().to_representation(date)

    @extend_schema_field(serializers.DateTimeField(allow_null=True))
    def get_archives_at(self, obj: Listing) -> str | None:
        date = self._owner_dates(obj)[1]
        return None if date is None else serializers.DateTimeField().to_representation(date)

    @extend_schema_field(ListingBoostSerializer(allow_null=True))
    def get_boost(self, obj: Listing) -> dict[str, Any] | None:
        if obj.shop.owner_id != self.context["viewer_id"]:
            return None
        running = boost_services.in_progress(obj)
        if running is None:
            return None
        left = running.ends_at - timezone.now()
        return dict(
            ListingBoostSerializer(
                {
                    "commune": {"code": running.commune_code, "name": running.commune_name},
                    "ends_at": None if running.paused else running.ends_at,
                    "paused": running.paused,
                    "remaining_seconds": round(left.total_seconds()) if running.paused else None,
                }
            ).data
        )

    @extend_schema_field(ListingShopSerializer)
    def get_shop(self, obj: Listing) -> dict[str, Any]:
        return dict(ListingShopSerializer(self.context["shops"][obj.shop_id]).data)

    @extend_schema_field(
        serializers.ChoiceField(
            choices=[c for c in Listing.PublicationError.choices if c[0]], allow_null=True
        )
    )
    def get_publication_error(self, obj: Listing) -> str | None:
        return obj.publication_error or None

    @extend_schema_field(ListingPhotoSerializer(many=True))
    def get_photos(self, obj: Listing) -> list[dict[str, Any]]:
        states, images = self.context["states"], self.context["images"]
        return [
            {
                "media_id": str(photo.media_id),
                "position": photo.position,
                "status": states.get(photo.media_id, "deleted"),
                "images": {
                    width: {"url": image.url, "width": image.width, "height": image.height}
                    for width, image in images.get(photo.media_id, {}).items()
                },
            }
            for photo in obj.photos.all()
        ]


def serialize_listings(listings: list[Listing], viewer_id: int | None) -> list[dict[str, Any]]:
    """Représentation d'une liste : vitrines et médias lus en une fois (pas de N+1)."""
    media_ids = [photo.media_id for item in listings for photo in item.photos.all()]
    context = {
        "viewer_id": viewer_id,
        "shops": shop_services.shop_summaries([item.shop_id for item in listings]),
        "states": media_services.media_states(media_ids),
        "images": media_services.public_images(media_ids),
    }
    return list(ListingSerializer(listings, many=True, context=context).data)
