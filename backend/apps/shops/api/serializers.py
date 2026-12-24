"""Sérialiseurs de la vitrine : écriture stricte, lecture compacte."""

from __future__ import annotations

import unicodedata
from typing import Any

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.accounts.phone import PhoneNumberError, normalize_phone
from apps.listings import services as media_services
from apps.referentials import selectors as ref_selectors

from .. import validators
from ..models import (
    CAPTION_MAX_LENGTH,
    MAX_REALIZATIONS,
    Shop,
    ShopPhoto,
    ShopRealization,
)
from . import schema  # noqa: F401  (extensions OpenAPI)

MAX_TRADES = 5


class StrictCharField(serializers.CharField):
    def to_internal_value(self, data: object) -> str:
        if not isinstance(data, str):
            self.fail("invalid")
        return super().to_internal_value(data)


class StrictIntegerField(serializers.IntegerField):
    """Entier JSON seulement (ni chaîne, ni booléen, ni décimal)."""

    def to_internal_value(self, data: object) -> int:
        if type(data) is not int:
            self.fail("invalid")
        return super().to_internal_value(data)


class _PhoneField(StrictCharField):
    """Mobile guinéen normalisé en E.164 ; `null` ou vide efface la valeur."""

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(max_length=32, allow_blank=True, allow_null=True, required=False, **kwargs)

    def to_internal_value(self, data: object) -> str:
        value = super().to_internal_value(data).strip()
        if not value:
            return ""
        try:
            return normalize_phone(value)
        except PhoneNumberError as exc:
            raise serializers.ValidationError(exc.message) from None


class _JsonValidatedField(serializers.Field):
    validator: Any

    def to_internal_value(self, data: Any) -> Any:
        try:
            return type(self).validator(data)
        except ValueError as exc:
            raise serializers.ValidationError(str(exc)) from None

    def to_representation(self, value: Any) -> Any:
        return value


class LocationField(_JsonValidatedField):
    validator = staticmethod(validators.validate_location)

    def to_representation(self, value: Any) -> dict[str, float]:
        return {"lat": round(value.y, 6), "lng": round(value.x, 6)}


class OpeningHoursField(_JsonValidatedField):
    validator = staticmethod(validators.validate_opening_hours)


class _StrictFieldsMixin:
    """Tout champ inconnu (ou non modifiable) est refusé (400)."""

    def to_internal_value(self, data: Any) -> Any:
        if isinstance(data, dict):
            unknown = set(data) - set(self.fields)  # type: ignore[attr-defined]
            if unknown:
                message = "Champ non modifiable ou inconnu."
                raise serializers.ValidationError({name: [message] for name in sorted(unknown)})
        return super().to_internal_value(data)  # type: ignore[misc]


class ShopWriteSerializer(_StrictFieldsMixin, serializers.Serializer):
    """Création et PATCH. Seuls ces champs sont acceptés : tout autre (status, owner...) -> 400."""

    name = StrictCharField(max_length=100, help_text="Nom de la vitrine (100 car. max).")
    trades = serializers.ListField(
        child=StrictCharField(max_length=60),
        required=False,
        max_length=MAX_TRADES,
        help_text="Codes de métiers (`GET /api/v1/ref/trades/`), 5 au plus.",
    )
    quartier = StrictCharField(
        max_length=60,
        required=False,
        allow_null=True,
        help_text="Code du quartier (`GET /api/v1/ref/communes/`) ; la commune en découle.",
    )
    location = LocationField(
        required=False,
        allow_null=True,
        help_text='Position `{"lat", "lng"}` (WGS84), à l\'intérieur de la Guinée.',
    )
    opening_hours = OpeningHoursField(
        required=False,
        help_text=(
            'Horaires par jour (`mon`..`sun`) : `{"mon": [["08:00", "12:00"], ["14:00", "18:00"]]}`'
            ". Jour absent ou `[]` = fermé."
        ),
    )
    phone = _PhoneField(help_text="Téléphone de l'établissement (mobile guinéen).")
    whatsapp = _PhoneField(
        help_text="Numéro WhatsApp (mobile guinéen). Le lien `wa.me` est construit par le serveur."
    )

    def validate_trades(self, codes: list[str]) -> list[Any]:
        unique = list(dict.fromkeys(codes))
        found = {t.code: t for t in ref_selectors.active_trades().filter(code__in=unique)}
        unknown = [c for c in unique if c not in found]
        if unknown:
            raise serializers.ValidationError(f"Métier inconnu ou inactif : {', '.join(unknown)}.")
        return [found[c] for c in unique]

    def validate_quartier(self, code: str | None) -> Any:
        if code is None:
            return None
        quartier = ref_selectors.active_quartiers().filter(code=code).first()
        if quartier is None:
            raise serializers.ValidationError("Quartier inconnu ou inactif.")
        return quartier

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if "whatsapp" in attrs:
            attrs["whatsapp_phone"] = attrs.pop("whatsapp") or ""
        if "phone" in attrs:
            attrs["phone"] = attrs["phone"] or ""
        return attrs


class PhotoCreateSerializer(serializers.Serializer):
    key = StrictCharField(
        max_length=200,
        help_text="Clé d'objet de la photo déjà téléversée : `shops/<id_vitrine>/<fichier>.jpg`.",
    )

    def validate_key(self, key: str) -> str:
        match = validators.PHOTO_KEY.match(key)
        if match is None or int(match["shop_id"]) != self.context["shop_id"]:
            raise serializers.ValidationError(
                "Clé invalide : attendu shops/<id de la vitrine>/<fichier>.(jpg|jpeg|png|webp)."
            )
        return key


class PhotoSerializer(serializers.ModelSerializer):
    key = serializers.CharField(source="storage_key")

    class Meta:
        model = ShopPhoto
        fields = ["id", "key"]


class _RefSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()


class ShopSerializer(serializers.ModelSerializer):
    """Lecture compacte ; aucune donnée sur le propriétaire."""

    trades = serializers.SerializerMethodField()
    quartier = _RefSerializer(allow_null=True)
    commune = serializers.SerializerMethodField()
    location = LocationField(read_only=True, allow_null=True)
    whatsapp_url = serializers.SerializerMethodField()
    photos = PhotoSerializer(many=True)

    class Meta:
        model = Shop
        fields = [
            "id",
            "name",
            "status",
            "trades",
            "quartier",
            "commune",
            "location",
            "opening_hours",
            "phone",
            "whatsapp_url",
            "photos",
        ]

    def get_trades(self, obj: Shop) -> list[str]:
        return [t.code for t in obj.trades.all()]

    def get_commune(self, obj: Shop) -> dict[str, str] | None:
        if obj.quartier is None:
            return None
        commune = obj.quartier.commune
        return {"code": commune.code, "name": commune.name}

    def get_whatsapp_url(self, obj: Shop) -> str | None:
        if not obj.whatsapp_phone:
            return None
        return f"https://wa.me/{obj.whatsapp_phone.lstrip('+')}"


class QrLinksSerializer(serializers.Serializer):
    short_code = serializers.CharField()
    short_url = serializers.URLField()
    qr_url = serializers.URLField()
    version = serializers.IntegerField()
    rotated_at = serializers.DateTimeField(allow_null=True)


class _CaptionField(StrictCharField):
    """Texte brut sur une ligne : blancs réunis, caractères de contrôle refusés."""

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(
            max_length=CAPTION_MAX_LENGTH,
            allow_blank=True,
            help_text="Texte brut, 200 caractères au plus ; les numéros de téléphone sont masqués.",
            **kwargs,
        )

    def to_internal_value(self, data: object) -> str:
        value = " ".join(super().to_internal_value(data).split())
        if any(unicodedata.category(char) == "Cc" for char in value):
            raise serializers.ValidationError("Caractères non autorisés.")
        return value


class RealizationCreateSerializer(_StrictFieldsMixin, serializers.Serializer):
    """Média à ajouter à la galerie et sa légende."""

    media_id = serializers.UUIDField(
        help_text="Identifiant d'un média « prêt » du propriétaire (`POST /media/upload-url/`)."
    )
    caption = _CaptionField(required=False, default="")


class RealizationUpdateSerializer(_StrictFieldsMixin, serializers.Serializer):
    """Nouvelle légende (vide pour l'effacer)."""

    caption = _CaptionField()


class RealizationOrderSerializer(_StrictFieldsMixin, serializers.Serializer):
    """Nouvel ordre de la galerie."""

    ids = serializers.ListField(
        child=StrictIntegerField(min_value=1),
        allow_empty=True,
        max_length=MAX_REALIZATIONS,
        help_text="Tous les identifiants de la galerie, dans l'ordre voulu.",
    )


class ThumbnailSerializer(serializers.Serializer):
    url = serializers.URLField()
    width = serializers.IntegerField()
    height = serializers.IntegerField()


class ThumbnailsSerializer(serializers.Serializer):
    def get_fields(self) -> dict[str, serializers.Field]:
        # Les noms (largeurs maximales) ne sont pas des identifiants Python.
        return {width: ThumbnailSerializer() for width in ("200", "600", "1200")}


class RealizationSerializer(serializers.ModelSerializer):
    """Réalisation de la galerie : légende, rang et miniatures publiques."""

    # `context["images"]` : résultat de `listings.services.public_images` (un seul appel).
    caption = serializers.CharField(read_only=True)
    position = serializers.IntegerField(read_only=True)
    images = serializers.SerializerMethodField()

    class Meta:
        model = ShopRealization
        fields = ["id", "caption", "position", "images"]

    @extend_schema_field(ThumbnailsSerializer)
    def get_images(self, obj: ShopRealization) -> dict[str, dict[str, Any]]:
        images = self.context["images"].get(obj.media_id, {})
        return {
            key: {"url": image.url, "width": image.width, "height": image.height}
            for key, image in images.items()
        }


class RealizationOrderResponseSerializer(serializers.Serializer):
    results = RealizationSerializer(many=True)


def serialize_realizations(realizations: list[ShopRealization]) -> list[dict[str, Any]]:
    """Représentation d'une liste : les miniatures sont lues en une fois (pas de N+1)."""
    images = media_services.public_images([item.media_id for item in realizations])
    visible = [item for item in realizations if item.media_id in images]
    return list(RealizationSerializer(visible, many=True, context={"images": images}).data)
