"""Sérialiseurs des paiements."""

from typing import Any

from rest_framework import serializers

from apps.accounts.phone import normalize_phone

from ..models import Operator, PaymentOrder, Product


class OrderCreateSerializer(serializers.Serializer):
    product = serializers.ChoiceField(choices=[Product.LISTING_BOOST.value])
    listing_id = serializers.IntegerField(min_value=1, max_value=2**63 - 1)
    duration_days = serializers.IntegerField(min_value=1, max_value=365)
    commune = serializers.SlugField(max_length=60, help_text="Code de la commune (zone du boost).")
    operator = serializers.ChoiceField(choices=Operator.choices)

    def to_internal_value(self, data: Any) -> Any:
        # Le montant est fixé par le serveur : tout champ non prévu est refusé, pas ignoré.
        if hasattr(data, "keys"):
            unknown = sorted(set(data.keys()) - set(self.fields))
            if unknown:
                raise serializers.ValidationError(
                    {name: ["Champ non accepté."] for name in unknown}
                )
        return super().to_internal_value(data)


class CommuneRefSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()


class OrderSerializer(serializers.ModelSerializer):
    listing_id = serializers.IntegerField(source="target_id", allow_null=True)
    commune = CommuneRefSerializer(allow_null=True)
    currency = serializers.SerializerMethodField()

    class Meta:
        model = PaymentOrder
        fields = [
            "id",
            "product",
            "listing_id",
            "duration_days",
            "commune",
            "amount",
            "currency",
            "operator",
            "status",
            "created_at",
            "expires_at",
            "paid_at",
        ]
        read_only_fields = [
            "id",
            "product",
            "duration_days",
            "amount",
            "operator",
            "status",
            "created_at",
            "expires_at",
            "paid_at",
        ]

    def get_currency(self, order: PaymentOrder) -> str:
        return "GNF"


class PayRequestSerializer(serializers.Serializer):
    payer_phone = serializers.CharField(
        required=False,
        max_length=40,
        help_text="Numéro qui paie, exigé pour `mtn_momo` ; transmis à l'opérateur, non conservé.",
    )

    def validate_payer_phone(self, value: str) -> str:
        return normalize_phone(value)


class PaymentStartSerializer(OrderSerializer):
    payment_url = serializers.CharField(
        help_text="Page de paiement à ouvrir ; vide si la demande est à valider sur le téléphone."
    )

    class Meta(OrderSerializer.Meta):
        fields = [*OrderSerializer.Meta.fields, "payment_url"]


class ReceiptSerializer(serializers.ModelSerializer):
    """Données du reçu : rien qui identifie la personne."""

    order_id = serializers.IntegerField(source="pk")
    listing_id = serializers.IntegerField(source="target_id", allow_null=True)
    currency = serializers.SerializerMethodField()

    class Meta:
        model = PaymentOrder
        fields = [
            "receipt_number",
            "order_id",
            "product",
            "listing_id",
            "duration_days",
            "amount",
            "currency",
            "operator",
            "provider_reference",
            "status",
            "paid_at",
        ]
        read_only_fields = [
            "receipt_number",
            "product",
            "duration_days",
            "amount",
            "operator",
            "provider_reference",
            "status",
            "paid_at",
        ]

    def get_currency(self, order: PaymentOrder) -> str:
        return "GNF"
