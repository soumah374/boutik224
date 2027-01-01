"""Sérialiseurs de la recherche de vitrines : paramètres validés strictement, cartes compactes."""

from typing import Any

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.referentials import selectors as ref_selectors
from apps.shops import services as shop_services

from .serializers import (
    MAX_QUERY_LENGTH,
    SearchQuerySerializer,
    SearchShopSerializer,
    _ImagesSerializer,
)

MIN_NAME_LENGTH = 2


class ShopQuerySerializer(serializers.Serializer):
    q = serializers.CharField(
        max_length=MAX_QUERY_LENGTH,
        required=False,
        allow_blank=True,
        help_text=(
            "Nom cherché : 2 lettres ou chiffres au moins, 100 caractères au plus, 8 mots "
            "porteurs de sens. Vide : pas de recherche par nom."
        ),
    )
    trade = serializers.CharField(max_length=60, required=False, help_text="Code de métier.")
    commune = serializers.CharField(max_length=60, required=False, help_text="Code de commune.")
    quartier = serializers.CharField(max_length=60, required=False, help_text="Code de quartier.")

    def validate_q(self, text: str) -> str:
        """La forme comparée du nom, vide sans saisie."""
        if not text:
            return ""
        key = shop_services.name_search_key(text)
        if len(key.replace(" ", "")) < MIN_NAME_LENGTH:
            raise serializers.ValidationError("Au moins 2 lettres ou chiffres.")
        return key

    validate_trade = SearchQuerySerializer.validate_trade
    validate_commune = SearchQuerySerializer.validate_commune

    def validate_quartier(self, code: str) -> int:
        quartier = ref_selectors.active_quartiers().filter(code=code).first()
        if quartier is None:
            raise serializers.ValidationError("Quartier inconnu ou inactif.")
        return quartier.pk


class ShopCardSerializer(SearchShopSerializer):
    images = serializers.SerializerMethodField(
        help_text="Photo de couverture, comme sur la page de la vitrine ; vide sans photo."
    )

    @extend_schema_field(_ImagesSerializer)
    def get_images(self, obj: dict[str, Any]) -> dict[str, dict[str, Any]]:
        return {
            width: {"url": image.url, "width": image.width, "height": image.height}
            for width, image in obj["images"].items()
        }


class ShopCardPageSerializer(serializers.Serializer):
    next = serializers.URLField(allow_null=True, help_text="Page suivante, ou `null`.")
    results = ShopCardSerializer(many=True)
