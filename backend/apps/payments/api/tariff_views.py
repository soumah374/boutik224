"""Prix des boosts en vigueur, affichés avant la commande (BE-065)."""

from typing import cast

from django.utils import timezone
from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.core.api.schema_hooks import ERROR_REF
from apps.referentials import selectors as referential_selectors

from .. import selectors
from ..errors import InvalidTariffError, TariffsNotProfessionalError
from ..models import Product


class BoostPriceSerializer(serializers.Serializer):
    duration_days = serializers.IntegerField()
    commune = serializers.CharField(
        allow_null=True,
        help_text="Code de la commune si le prix lui est propre ; `null` : général.",
    )
    amount = serializers.IntegerField(help_text="Montant en GNF.")
    currency = serializers.CharField()


class BoostPriceListSerializer(serializers.Serializer):
    results = BoostPriceSerializer(many=True)


class CommuneQuerySerializer(serializers.Serializer):
    commune = serializers.CharField(max_length=50, help_text="Code de la commune visée.")


class BoostPriceView(APIView):
    @extend_schema(
        operation_id="payments_tariffs_list",
        tags=["Paiements"],
        summary="Prix des boosts en vigueur dans une commune",
        description=(
            "Comptes professionnels. Un prix par durée en vente, la plus courte d'abord : celui de "
            "la commune s'il existe, sinon le général. Liste vide : aucun boost n'est en vente. Le "
            "montant qui fait foi est celui de la commande, figé à sa création."
        ),
        parameters=[CommuneQuerySerializer],
        responses={
            200: BoostPriceListSerializer,
            400: OpenApiResponse(
                description="Commune absente ou inconnue (`validation_error`).",
                response={"$ref": ERROR_REF},
            ),
            401: OpenApiResponse(description="Non authentifié.", response={"$ref": ERROR_REF}),
            403: OpenApiResponse(
                description="Réservé aux professionnels (`not_professional`).",
                response={"$ref": ERROR_REF},
            ),
        },
        examples=[
            OpenApiExample(
                "Prix",
                value={
                    "results": [
                        {"duration_days": 7, "commune": None, "amount": 1, "currency": "GNF"}
                    ]
                },
                response_only=True,
            )
        ],
    )
    def get(self, request: Request) -> Response:
        if cast(User, request.user).role != User.Role.PRO:
            raise TariffsNotProfessionalError()
        query = CommuneQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        commune = referential_selectors.active_commune(query.validated_data["commune"])
        if commune is None:
            raise InvalidTariffError(details={"commune": ["Commune inconnue."]})
        tariffs = selectors.tariffs_for_commune(
            Product.LISTING_BOOST, commune.pk, at=timezone.now()
        )
        rows = [
            {
                "duration_days": tariff.duration_days,
                "commune": tariff.commune.code if tariff.commune else None,
                "amount": tariff.amount,
                "currency": "GNF",
            }
            for tariff in tariffs
        ]
        return Response(BoostPriceListSerializer({"results": rows}).data)
