"""Sérialiseurs de la recherche : paramètres validés strictement, cartes compactes."""

from __future__ import annotations

import math
from typing import Any

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.core.api.thumbnails import ThumbnailSerializer
from apps.listings import listing_services
from apps.referentials import selectors as ref_selectors

from .. import selectors

MAX_QUERY_LENGTH = 100
MIN_RADIUS_KM = 0.1
MAX_RADIUS_KM = 100.0


class _FiniteFloatField(serializers.FloatField):
    """Ni `nan` ni `inf`, que les bornes min / max laissent passer."""

    def to_internal_value(self, data: Any) -> float:
        value = super().to_internal_value(data)
        if not math.isfinite(value):
            self.fail("invalid")
        return value


class SearchQuerySerializer(serializers.Serializer):
    q = serializers.CharField(
        max_length=MAX_QUERY_LENGTH,
        required=False,
        allow_blank=True,
        help_text=(
            "Mots cherchés (8 au plus), sans égard aux accents, à la casse ni au pluriel, dans le "
            "titre, la description, le nom et les métiers de la vitrine et la catégorie. Tous les "
            "mots doivent être trouvés."
        ),
    )
    category = serializers.CharField(
        max_length=60, required=False, help_text="Code ; une racine inclut ses sous-catégories."
    )
    trade = serializers.CharField(max_length=60, required=False, help_text="Code de métier.")
    commune = serializers.CharField(max_length=60, required=False, help_text="Code de commune.")
    kind = serializers.ChoiceField(choices=listing_services.KIND_CHOICES, required=False)
    lat = _FiniteFloatField(min_value=-90, max_value=90, required=False)
    lng = _FiniteFloatField(min_value=-180, max_value=180, required=False)
    radius_km = _FiniteFloatField(
        min_value=MIN_RADIUS_KM,
        max_value=MAX_RADIUS_KM,
        required=False,
        help_text="Rayon autour de la position (`lat` et `lng` obligatoires).",
    )
    sort = serializers.ChoiceField(
        choices=selectors.SORTS,
        required=False,
        help_text="Défaut : `distance` avec une position, sinon `recent`.",
    )

    def validate_category(self, code: str) -> list[int]:
        category = ref_selectors.active_category(code)
        if category is None:
            raise serializers.ValidationError("Catégorie inconnue ou inactive.")
        return ref_selectors.category_subtree_ids(category)

    def validate_trade(self, code: str) -> str:
        if not ref_selectors.active_trades().filter(code=code).exists():
            raise serializers.ValidationError("Métier inconnu ou inactif.")
        return code

    def validate_commune(self, code: str) -> int:
        commune = ref_selectors.active_communes().filter(code=code).first()
        if commune is None:
            raise serializers.ValidationError("Commune inconnue ou inactive.")
        return commune.pk

    def validate(self, attrs: dict[str, Any]) -> selectors.Criteria:
        lat, lng = attrs.get("lat"), attrs.get("lng")
        if (lat is None) != (lng is None):
            missing = "lat" if lat is None else "lng"
            raise serializers.ValidationError({missing: ["`lat` et `lng` vont ensemble."]})
        position = None if lat is None or lng is None else (lat, lng)
        sort = attrs.get("sort")
        radius = attrs.get("radius_km")
        if position is None:
            if radius is not None:
                raise serializers.ValidationError({"radius_km": ["Position obligatoire."]})
            if sort == selectors.SORT_DISTANCE:
                raise serializers.ValidationError({"sort": ["Position obligatoire."]})
        default = selectors.SORT_RECENT if position is None else selectors.SORT_DISTANCE
        return selectors.Criteria(
            sort=sort or default,
            q=attrs.get("q", ""),
            category_ids=attrs.get("category"),
            trade=attrs.get("trade"),
            commune_id=attrs.get("commune"),
            kind=attrs.get("kind"),
            position=position,
            radius_m=None if radius is None else round(radius * 1000),
        )


class SearchRefSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()


class SearchShopSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    quartier = SearchRefSerializer(allow_null=True)
    commune = SearchRefSerializer(allow_null=True)
    trades = serializers.ListField(child=serializers.CharField())
    rating_average = serializers.FloatField(allow_null=True, help_text="`null` sans avis.")
    rating_count = serializers.IntegerField()


class _ImagesSerializer(serializers.Serializer):
    def get_fields(self) -> dict[str, serializers.Field]:
        return {width: ThumbnailSerializer(required=False) for width in ("200", "600", "1200")}


class SearchResultSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    kind = serializers.ChoiceField(choices=listing_services.KIND_CHOICES)
    title = serializers.CharField()
    price = serializers.IntegerField(allow_null=True, help_text="GNF ; `null` = sur devis.")
    category = SearchRefSerializer(allow_null=True)
    shop = SearchShopSerializer()
    images = serializers.SerializerMethodField(help_text="Première photo prête ; vide sans photo.")
    published_at = serializers.DateTimeField(allow_null=True)
    distance_m = serializers.IntegerField(
        allow_null=True, help_text="Arrondie à 100 m ; `null` sans position."
    )
    is_boosted = serializers.BooleanField(help_text="Mise en tête par un boost dans cette zone.")

    @extend_schema_field(_ImagesSerializer)
    def get_images(self, obj: dict[str, Any]) -> dict[str, dict[str, Any]]:
        return {
            width: {"url": image.url, "width": image.width, "height": image.height}
            for width, image in obj["images"].items()
        }


class SearchPageSerializer(serializers.Serializer):
    next = serializers.URLField(allow_null=True, help_text="Page suivante, ou `null`.")
    results = SearchResultSerializer(many=True)
