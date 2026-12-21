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
        request=serializers.OtpPhoneSerializer,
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
            202: serializers.OtpExpirySerializer,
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
        serializer = serializers.OtpPhoneSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.request_otp(serializer.validated_data["phone"], get_client_ip(request))
        return Response(
            {"expires_in": int(settings.OTP_TTL_SECONDS)}, status=status.HTTP_202_ACCEPTED
        )


class OtpVerifyView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes: list = []

    @extend_schema(
        operation_id="auth_otp_verify",
        tags=["Authentification"],
        summary="Vérifier le code OTP et obtenir les jetons",
        description=(
            "Vérifie le code reçu par SMS. Connexion et inscription partagent ce point d'entrée : "
            "le compte est créé au premier passage réussi (`is_new_user`). Le code est à usage "
            "unique et n'autorise que 3 essais ; au 3e échec il est invalidé (redemander un code). "
            "Code faux, expiré, invalidé, jamais demandé ou numéro inconnu : TOUJOURS la même "
            "réponse 401 `invalid_otp` (sans nombre d'essais restants). Le jeton de "
            "rafraîchissement est lié à `device_id` : une reconnexion sur le même appareil "
            "remplace l'ancien. Quota : 20 requêtes / 15 min par IP (429 `rate_limited`)."
        ),
        request=serializers.OtpVerifySerializer,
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
            200: serializers.TokenPairSerializer,
            400: _error("Corps invalide : numéro, code ou appareil (`validation_error`)."),
            401: _error("Code invalide, expiré ou invalidé (`invalid_otp`)."),
            403: _error("Compte désactivé (`account_disabled`), code prouvé."),
            429: _error("Quota dépassé (`rate_limited`) ; voir l'en-tête `Retry-After`."),
            503: _error("Vérification impossible pour le moment (`otp_unavailable`), réessayer."),
        },
        examples=[
            OpenApiExample(
                "Requête",
                value={
                    "phone": "622 12 34 56",
                    "code": "048213",
                    "device_id": "0b6f3c1e-8a52-4d0a-9c1b-2f7e5a4d9c11",
                    "device_name": "Tecno Spark",
                },
                request_only=True,
            ),
            OpenApiExample(
                "Jetons émis",
                value={
                    "access": "eyJhbGciOiJIUzI1NiIs...",
                    "refresh": "eyJhbGciOiJIUzI1NiIs...",
                    "access_expires_in": 900,
                    "refresh_expires_in": 2592000,
                    "is_new_user": True,
                },
                response_only=True,
                status_codes=["200"],
            ),
            OpenApiExample(
                "Code invalide",
                value={"code": "invalid_otp", "message": "Code invalide ou expiré.", "details": {}},
                response_only=True,
                status_codes=["401"],
            ),
            OpenApiExample(
                "Compte désactivé",
                value={
                    "code": "account_disabled",
                    "message": "Ce compte est désactivé. Contactez le support.",
                    "details": {},
                },
                response_only=True,
                status_codes=["403"],
            ),
        ],
    )
    def post(self, request: Request) -> Response:
        services.enforce_verify_quota(get_client_ip(request))
        serializer = serializers.OtpVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        result = services.verify_otp(
            data["phone"], data["code"], data["device_id"], data.get("device_name", "")
        )
        issued = result.tokens
        return Response(
            {
                "access": issued.access,
                "refresh": issued.refresh,
                "access_expires_in": issued.access_expires_in,
                "refresh_expires_in": issued.refresh_expires_in,
                "is_new_user": result.is_new_user,
            },
            headers={"Cache-Control": "no-store"},
        )
