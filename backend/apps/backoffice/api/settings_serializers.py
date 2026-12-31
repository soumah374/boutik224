"""Sérialiseurs du paramétrage (BE-065)."""

from typing import Any

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.core.api.fields import PlainTextField, StrictFieldsMixin, StrictIntegerField
from apps.payments import selectors as payment_selectors
from apps.payments import tariff_services

from .. import settings_services
from ..models import SettingChange

# Garde-fous de saisie, pas des règles commerciales.
MAX_AMOUNT = 1_000_000_000
MAX_DURATION_DAYS = 365


class TariffCommuneSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()


class TariffSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    product = serializers.CharField()
    duration_days = serializers.IntegerField()
    commune = TariffCommuneSerializer(allow_null=True, help_text="`null` : toutes les communes.")
    amount = serializers.IntegerField(help_text="Montant en GNF.")
    currency = serializers.SerializerMethodField()
    effective_from = serializers.DateTimeField()
    created_at = serializers.DateTimeField()
    state = serializers.ChoiceField(choices=payment_selectors.TariffState.ALL)
    withdrawn_at = serializers.SerializerMethodField()

    def get_currency(self, obj: Any) -> str:
        return "GNF"

    @extend_schema_field(serializers.DateTimeField(allow_null=True))
    def get_withdrawn_at(self, obj: Any) -> str | None:
        withdrawal = getattr(obj, "withdrawal", None)
        if withdrawal is None:
            return None
        return serializers.DateTimeField().to_representation(withdrawal.withdrawn_at)


class TariffFilterSerializer(serializers.Serializer):
    state = serializers.ChoiceField(choices=payment_selectors.TariffState.ALL, required=False)


def _reason() -> PlainTextField:
    return PlainTextField(
        max_length=settings_services.REASON_MAX_LENGTH,
        help_text="Motif, lu par l'équipe seule. Aucune donnée personnelle.",
    )


class TariffWriteSerializer(StrictFieldsMixin, serializers.Serializer):
    product = serializers.ChoiceField(
        choices=tariff_services.SOLD_PRODUCTS, default=tariff_services.SOLD_PRODUCTS[0][0]
    )
    duration_days = StrictIntegerField(min_value=1, max_value=MAX_DURATION_DAYS)
    commune = serializers.CharField(
        max_length=50,
        required=False,
        allow_null=True,
        help_text="Code de commune ; absent ou `null` : toutes les communes.",
    )
    amount = StrictIntegerField(min_value=1, max_value=MAX_AMOUNT, help_text="Montant en GNF.")
    effective_from = serializers.DateTimeField(
        required=False, help_text="Date d'effet, jamais passée ; absente : tout de suite."
    )
    reason = _reason()


class TariffWithdrawSerializer(StrictFieldsMixin, serializers.Serializer):
    reason = _reason()


class DurationSerializer(serializers.Serializer):
    key = serializers.CharField()
    label = serializers.CharField()  # type: ignore[assignment]  # champ, pas Field.label
    value_days = serializers.IntegerField(help_text="Valeur appliquée aux droits qui naissent.")
    default_days = serializers.IntegerField(help_text="Valeur tant que rien n'est saisi.")
    min_days = serializers.IntegerField()
    max_days = serializers.IntegerField()


class DurationListSerializer(serializers.Serializer):
    results = DurationSerializer(many=True)


class DurationWriteSerializer(StrictFieldsMixin, serializers.Serializer):
    value_days = StrictIntegerField(min_value=1, max_value=100_000)
    reason = _reason()


class SettingChangeSerializer(serializers.ModelSerializer):
    class Meta:
        model = SettingChange
        fields = [
            "id",
            "kind",
            "key",
            "tariff_id",
            "old_value",
            "new_value",
            "reason",
            "author_id",
            "created_at",
        ]
        read_only_fields = fields


class SettingChangeFilterSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=SettingChange.Kind.choices, required=False)
