"""Sérialiseurs des transactions. La vue vitrine n'expose rien du client."""

from typing import Any

from rest_framework import serializers

from apps.shops import services as shop_services

from .. import review_services, services
from ..models import Dispute, Transaction

# Large marge sur une URL scannée (hôte + /q/ + jeton d'une soixantaine de caractères).
MAX_SCANNED_LENGTH = 500


class QrScanSerializer(serializers.Serializer):
    qr_token = serializers.CharField(
        max_length=MAX_SCANNED_LENGTH,
        help_text="Jeton du QR, ou URL complète scannée (`…/q/<jeton>/`).",
    )


class ShopTransactionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Transaction
        fields = ["id", "method", "status", "day", "created_at", "confirmed_at"]
        read_only_fields = fields


class SmsInitiateSerializer(serializers.Serializer):
    phone = serializers.CharField(
        max_length=40, help_text="Numéro mobile guinéen du client (jamais renvoyé)."
    )


class SmsCodeSerializer(serializers.Serializer):
    code = serializers.RegexField(r"^[0-9]{6}\Z", help_text="Code dicté par le client.")


class PendingTransactionSerializer(ShopTransactionSerializer):
    class Meta(ShopTransactionSerializer.Meta):
        fields = [*ShopTransactionSerializer.Meta.fields, "expires_at"]
        read_only_fields = fields


class DisputeRequestSerializer(serializers.Serializer):
    reason = serializers.CharField(
        max_length=services.REASON_MAX_LENGTH, help_text="Motif, lu par la modération seule."
    )

    def validate_reason(self, value: str) -> str:
        cleaned = services.clean_reason(value)
        if not cleaned:
            raise serializers.ValidationError("Ce champ ne peut être vide.")
        return cleaned


class DisputeSerializer(serializers.ModelSerializer):
    transaction_id = serializers.IntegerField()

    class Meta:
        model = Dispute
        fields = ["transaction_id", "status", "created_at"]
        read_only_fields = fields


class TransactionShopSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField(help_text="Vide si la vitrine a été supprimée.")


class ClientTransactionSerializer(serializers.Serializer):
    """Forme d'une transaction côté client (contrat ; rendue par `client_representation`)."""

    id = serializers.IntegerField()
    shop = TransactionShopSerializer()
    method = serializers.ChoiceField(choices=Transaction.Method.choices)
    status = serializers.ChoiceField(choices=Transaction.Status.choices)
    day = serializers.DateField(
        help_text="Jour de Conakry de la confirmation (de la demande tant qu'elle est en attente)."
    )
    created_at = serializers.DateTimeField()
    confirmed_at = serializers.DateTimeField(allow_null=True)
    dispute_status = serializers.ChoiceField(
        choices=Dispute.Status.choices, allow_null=True, help_text="Nul : non contestée."
    )
    reviewable = serializers.BooleanField(help_text="Un avis peut encore être donné.")


def client_representation(items: list[Transaction]) -> list[dict[str, Any]]:
    """Vitrines résumées en deux requêtes pour toute la page (pas de N+1)."""
    shops = shop_services.shop_summaries([item.shop_id for item in items])
    windows = review_services.review_windows()
    return [
        {
            **ShopTransactionSerializer(item).data,
            "shop": {"id": item.shop_id, "name": shops[item.shop_id].name},
            "dispute_status": getattr(getattr(item, "dispute", None), "status", None),
            "reviewable": review_services.is_reviewable(item, windows),
        }
        for item in items
    ]
