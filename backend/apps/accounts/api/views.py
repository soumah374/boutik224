from django.conf import settings
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiExample, OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.api.schema_hooks import ERROR_REF
from apps.core.client_ip import get_client_ip

from .. import services
from . import serializers


def _error(description: str) -> OpenApiResponse:
    return OpenApiResponse(description=description, response={"$ref": ERROR_REF})


class OtpRequestView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes: list = []

    @extend_schema(
        operation_id="auth_otp_request",
        tags=["Authentification"],
        summary="Demander un code OTP par SMS",
        description=(
            "Envoie un code à 6 chiffres par SMS au numéro indiqué. Sert à la connexion comme à "
            "l'inscription : la réponse est STRICTEMENT identique que le numéro corresponde à un "
            "compte ou non (aucune énumération de comptes). Le code est valable `expires_in` "
            "secondes ; une nouvelle demande remplace le précédent. Quotas : 3 demandes / 15 min "
            "par numéro et 10 demandes / heure par adresse IP (429 `rate_limited`, en-tête "
            "`Retry-After`). 202 : le SMS est remis au fournisseur, sa réception n'est pas "
            "garantie."
        ),
        request=serializers.OtpRequestSerializer,
        parameters=[
            OpenApiParameter(
                name="Retry-After",
                type=OpenApiTypes.INT,
                location=OpenApiParameter.HEADER,
                response=[429],
                description="Secondes à attendre avant de réessayer.",
            )
        ],
        responses={
            202: serializers.OtpRequestAcceptedSerializer,
            400: _error("Numéro invalide ou corps mal formé (`validation_error`, `parse_error`)."),
            429: _error("Quota dépassé (`rate_limited`) ; voir l'en-tête `Retry-After`."),
            503: _error("Envoi impossible pour le moment (`otp_unavailable`), réessayer."),
        },
        examples=[
            OpenApiExample("Requête", value={"phone": "622 12 34 56"}, request_only=True),
            OpenApiExample(
                "Code envoyé", value={"expires_in": 300}, response_only=True, status_codes=["202"]
            ),
            OpenApiExample(
                "Numéro invalide",
                value={
                    "code": "validation_error",
                    "message": "Données invalides.",
                    "details": {"phone": ["Numéro de téléphone invalide : ..."]},
                },
                response_only=True,
                status_codes=["400"],
            ),
            OpenApiExample(
                "Quota dépassé",
                value={
                    "code": "rate_limited",
                    "message": "Trop de demandes. Réessayez plus tard.",
                    "details": {"retry_after": 600},
                },
                response_only=True,
                status_codes=["429"],
            ),
        ],
    )
    def post(self, request: Request) -> Response:
        serializer = serializers.OtpRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.request_otp(serializer.validated_data["phone"], get_client_ip(request))
        return Response(
            {"expires_in": int(settings.OTP_TTL_SECONDS)}, status=status.HTTP_202_ACCEPTED
        )
