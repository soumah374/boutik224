"""Sérialiseurs des ambassadeurs : écriture stricte, lecture réduite au nécessaire."""

from __future__ import annotations

from typing import Any

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.core.api.fields import StrictCharField, StrictFieldsMixin
from apps.shops import services as shop_services
from apps.shops.api.serializers import LocationField

from ..models import Commission, Registration


class ReferralWriteSerializer(StrictFieldsMixin, serializers.Serializer):
    code = StrictCharField(
        max_length=20, help_text="Code de l'ambassadeur (6 caractères ; casse et tirets ignorés)."
    )


class ReferralSerializer(serializers.Serializer):
    code = serializers.CharField(source="ambassador.code")
    attached_at = serializers.DateTimeField()


class VisitWriteSerializer(StrictFieldsMixin, serializers.Serializer):
    location = LocationField(
        help_text=(
            'Position `{"lat", "lng"}` de l\'ambassadeur pendant la visite (obligatoire, jamais '
            "publiée) : 500 m au plus de la boutique."
        ),
    )


class VisitSerializer(serializers.Serializer):
    visited_at = serializers.DateTimeField()


class AmbassadorProfileSerializer(serializers.Serializer):
    code = serializers.CharField(help_text="Code à communiquer aux professionnels.")
    is_active = serializers.BooleanField()


class CommissionSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    registration_id = serializers.IntegerField()
    status = serializers.ChoiceField(choices=Commission.Status.choices)
    amount = serializers.IntegerField(
        allow_null=True, help_text="GNF ; nul : montant en attente de barème."
    )
    earned_at = serializers.DateTimeField()
    paid_at = serializers.DateTimeField(allow_null=True)


class _PlaceSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()


class ReferredShopSerializer(serializers.Serializer):
    """Vitrine inscrite : ni contact, ni propriétaire, ni position."""

    id = serializers.IntegerField()
    name = serializers.CharField(allow_blank=True)
    status = serializers.CharField(
        help_text="`registered`, `phone_verified`, `active`, `suspended`, `closed`."
    )
    trades = serializers.ListField(child=serializers.CharField())
    quartier = _PlaceSerializer(allow_null=True)
    commune = _PlaceSerializer(allow_null=True)


class RegistrationSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    attached_at = serializers.DateTimeField()
    shop = serializers.SerializerMethodField()
    field_verified = serializers.SerializerMethodField()
    commission = serializers.SerializerMethodField()

    # `context["shops"]` : résultat de `shops.services.shop_summaries` (pas de N+1).
    def _summary(self, obj: Registration) -> shop_services.ShopSummary:
        summary: shop_services.ShopSummary = self.context["shops"][obj.shop_id]
        return summary

    @extend_schema_field(ReferredShopSerializer)
    def get_shop(self, obj: Registration) -> dict[str, Any]:
        return dict(ReferredShopSerializer(self._summary(obj)).data)

    def get_field_verified(self, obj: Registration) -> bool:
        return self._summary(obj).field_verified

    @extend_schema_field(CommissionSerializer(allow_null=True))
    def get_commission(self, obj: Registration) -> dict[str, Any] | None:
        commission = getattr(obj, "commission", None)
        return None if commission is None else dict(CommissionSerializer(commission).data)


def serialize_registrations(registrations: list[Registration]) -> list[dict[str, Any]]:
    shops = shop_services.shop_summaries([item.shop_id for item in registrations])
    return list(RegistrationSerializer(registrations, many=True, context={"shops": shops}).data)
