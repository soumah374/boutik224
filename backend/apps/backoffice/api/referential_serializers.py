"""Sérialiseurs des référentiels du back-office (BE-062)."""

import unicodedata
from typing import Any

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.core.api.fields import StrictCharField, StrictFieldsMixin, StrictIntegerField
from apps.core.geo import LOCATION_SCHEMA, validate_location

from ..models import ReferentialChange

CODE_PATTERN = r"^[a-z0-9]+(-[a-z0-9]+)*$"
MAX_POSITION = 32_767
MAX_SYNONYMS_LENGTH = 1_000


@extend_schema_field(LOCATION_SCHEMA)
class CentroidField(serializers.Field):
    """`{"lat", "lng"}` en WGS84, à l'intérieur de la Guinée ; retourne `(lat, lng)`."""

    def to_internal_value(self, data: Any) -> tuple[float, float]:
        try:
            return validate_location(data)
        except ValueError as exc:
            raise serializers.ValidationError(str(exc)) from None


class CentroidReadSerializer(serializers.Serializer):
    lat = serializers.FloatField()
    lng = serializers.FloatField()


# ------------------------------------------------------------------------- lectures
class ReferenceItemSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()
    position = serializers.IntegerField()
    is_active = serializers.BooleanField()


class CommuneItemSerializer(ReferenceItemSerializer):
    centroid = CentroidReadSerializer(allow_null=True)


class QuartierItemSerializer(CommuneItemSerializer):
    commune = serializers.CharField(help_text="Code de la commune.")


class CategoryItemSerializer(ReferenceItemSerializer):
    parent = serializers.CharField(allow_null=True, help_text="Code de la racine.")  # type: ignore[assignment]  # champ, pas Field.parent


class TradeItemSerializer(ReferenceItemSerializer):
    synonyms = serializers.CharField(allow_blank=True)


# ------------------------------------------------------------------------- écritures
class OneLineField(StrictCharField):
    """Texte d'une ligne, sans caractère de contrôle."""

    def to_internal_value(self, data: object) -> str:
        value = super().to_internal_value(data)
        if any(unicodedata.category(char) == "Cc" for char in value):
            raise serializers.ValidationError("Caractères non autorisés.")
        return value


def _name() -> OneLineField:
    return OneLineField(max_length=100, help_text="Libellé affiché.")


class _UpdateSerializer(StrictFieldsMixin, serializers.Serializer):
    name = _name()
    position = StrictIntegerField(
        min_value=0, max_value=MAX_POSITION, required=False, help_text="Ordre d'affichage."
    )


class _CreateSerializer(_UpdateSerializer):
    code = serializers.RegexField(
        CODE_PATTERN,
        max_length=60,
        help_text="Identifiant stable (minuscules, chiffres, tirets). Ne change jamais ensuite.",
    )


def _centroid() -> CentroidField:
    return CentroidField(required=False, allow_null=True)


class CommuneUpdateSerializer(_UpdateSerializer):
    centroid = _centroid()


class CommuneCreateSerializer(_CreateSerializer):
    centroid = _centroid()


class QuartierUpdateSerializer(CommuneUpdateSerializer):
    commune = StrictCharField(max_length=60, help_text="Code de la commune.")


class QuartierCreateSerializer(CommuneCreateSerializer):
    commune = StrictCharField(max_length=60, help_text="Code de la commune.")


def _parent() -> StrictCharField:
    return StrictCharField(
        max_length=60,
        required=False,
        allow_null=True,
        help_text="Code d'une catégorie racine ; `null` : racine.",
    )


class CategoryUpdateSerializer(_UpdateSerializer):
    parent = _parent()  # type: ignore[assignment]  # champ, pas Field.parent


class CategoryCreateSerializer(_CreateSerializer):
    parent = _parent()  # type: ignore[assignment]  # champ, pas Field.parent


def _synonyms() -> OneLineField:
    return OneLineField(
        max_length=MAX_SYNONYMS_LENGTH,
        required=False,
        allow_blank=True,
        help_text="Appellations cherchées, séparées par des virgules. Non publiées.",
    )


class TradeUpdateSerializer(_UpdateSerializer):
    synonyms = _synonyms()


class TradeCreateSerializer(_CreateSerializer):
    synonyms = _synonyms()


# ------------------------------------------------------------------------- filtres et trace
class ActiveFilterSerializer(serializers.Serializer):
    is_active = serializers.BooleanField(required=False, default=None, allow_null=True)


class QuartierFilterSerializer(ActiveFilterSerializer):
    commune = serializers.CharField(max_length=60, required=False, help_text="Code de commune.")


class CategoryFilterSerializer(ActiveFilterSerializer):
    parent = serializers.CharField(max_length=60, required=False, help_text="Code de la racine.")  # type: ignore[assignment]  # champ, pas Field.parent


class ReferentialChangeSerializer(serializers.ModelSerializer):
    before = serializers.JSONField(allow_null=True)
    after = serializers.JSONField(allow_null=True)

    class Meta:
        model = ReferentialChange
        fields = ["id", "kind", "action", "code", "before", "after", "author_id", "created_at"]
        read_only_fields = fields


class ReferentialChangeFilterSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=ReferentialChange.Kind.choices, required=False)
    code = serializers.CharField(max_length=60, required=False)
