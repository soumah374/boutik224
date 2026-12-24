"""Sérialiseurs des annonces : écriture stricte, lecture compacte."""

from __future__ import annotations

import unicodedata
from typing import Any

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.core.api.fields import StrictCharField, StrictFieldsMixin, StrictIntegerField
from apps.referentials import selectors as ref_selectors
from apps.shops import services as shop_services

from ..models import (
    DESCRIPTION_MAX_LENGTH,
    MAX_PRICE_GNF,
    MAX_STOCK,
    MIN_PRICE_GNF,
    TITLE_MAX_LENGTH,
    Listing,
)


class _TextField(StrictCharField):
    """Texte brut : seuls les retours à la ligne et tabulations sont admis comme contrôles."""

    def to_internal_value(self, data: object) -> str:
        value = super().to_internal_value(data)
        if any(unicodedata.category(c) == "Cc" and c not in "\n\r\t" for c in value):
            raise serializers.ValidationError("Caractères non autorisés.")
        return value


class ListingUpdateSerializer(StrictFieldsMixin, serializers.Serializer):
    """PATCH : champs absents inchangés. Le type (`kind`) et l'état ne se modifient pas."""

    title = _TextField(
        max_length=TITLE_MAX_LENGTH,
        help_text="Texte brut ; les numéros de téléphone sont masqués.",
    )
    description = _TextField(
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

    def validate_category(self, code: str | None) -> Any:
        if code is None:
            return None
        category = ref_selectors.active_category(code)
        if category is None:
            raise serializers.ValidationError("Catégorie inconnue ou inactive.")
        return category


class ListingCreateSerializer(ListingUpdateSerializer):
    kind = serializers.ChoiceField(choices=Listing.Kind.choices)


class _RefSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()


class ListingShopSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    quartier = _RefSerializer(allow_null=True)
    commune = _RefSerializer(allow_null=True)
    trades = serializers.ListField(child=serializers.CharField())


class ListingSerializer(serializers.ModelSerializer):
    """Une annonce. `context["shops"]` : résumés des vitrines, lus en une fois."""

    shop = serializers.SerializerMethodField()
    category = _RefSerializer(allow_null=True)
    publication_error = serializers.SerializerMethodField()
    photos = serializers.SerializerMethodField()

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
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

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

    def get_photos(self, obj: Listing) -> list[dict[str, Any]]:
        return []


def serialize_listings(listings: list[Listing]) -> list[dict[str, Any]]:
    """Représentation d'une liste : vitrines lues en une fois (pas de N+1)."""
    shops = shop_services.shop_summaries([item.shop_id for item in listings])
    return list(ListingSerializer(listings, many=True, context={"shops": shops}).data)
