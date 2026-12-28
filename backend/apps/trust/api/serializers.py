"""Sérialiseurs des transactions. La vue vitrine n'expose rien du client."""

from typing import Any

from rest_framework import serializers

from apps.shops import services as shop_services

from ..models import Transaction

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


class TransactionShopSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField(help_text="Vide si la vitrine a été supprimée.")


class ClientTransactionSerializer(serializers.Serializer):
    """Forme d'une transaction côté client (contrat ; rendue par `client_representation`)."""

    id = serializers.IntegerField()
    shop = TransactionShopSerializer()
    method = serializers.ChoiceField(choices=Transaction.Method.choices)
    status = serializers.ChoiceField(choices=Transaction.Status.choices)
    day = serializers.DateField(help_text="Jour de Conakry.")
    created_at = serializers.DateTimeField()
    confirmed_at = serializers.DateTimeField(allow_null=True)


def client_representation(items: list[Transaction]) -> list[dict[str, Any]]:
    """Vitrines résumées en deux requêtes pour toute la page (pas de N+1)."""
    shops = shop_services.shop_summaries([item.shop_id for item in items])
    return [
        {
            **ShopTransactionSerializer(item).data,
            "shop": {"id": item.shop_id, "name": shops[item.shop_id].name},
        }
        for item in items
    ]
