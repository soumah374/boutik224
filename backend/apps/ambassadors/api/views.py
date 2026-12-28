from typing import cast

from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.core.api.schema_hooks import ERROR_REF
from apps.core.client_ip import get_client_ip

from .. import selectors, services
from . import serializers

TAG = "Ambassadeurs"


def _error(description: str) -> OpenApiResponse:
    return OpenApiResponse(description=description, response={"$ref": ERROR_REF})


def _user(request: Request) -> User:
    return cast(User, request.user)


class ReferralView(APIView):
    @extend_schema(
        operation_id="ambassadors_referral_create",
        tags=[TAG],
        summary="Saisir le code de mon ambassadeur",
        description=(
            "Réservé au professionnel, pour SA vitrine, avant sa première activation. En le "
            "saisissant, il accepte que l'ambassadeur voie le nom, les métiers, le quartier et "
            "l'état de sa vitrine (jamais son numéro). Une seule fois par vitrine ; rejouer le "
            "même code répond 200."
        ),
        request=serializers.ReferralWriteSerializer,
        responses={
            200: serializers.ReferralSerializer,
            201: serializers.ReferralSerializer,
            400: _error("Code inconnu ou désactivé (`invalid_ambassador_code`)."),
            401: _error("Non authentifié."),
            403: _error("Compte non professionnel (`not_professional`)."),
            409: _error(
                "Sans vitrine (`shop_required`), déjà rattachée (`already_referred`), déjà "
                "activée ou fermée (`referral_too_late`), ou son propre code (`self_referral`)."
            ),
            429: _error("Trop d'essais (`rate_limited`)."),
        },
        examples=[OpenApiExample("Requête", value={"code": "K7M2QX"}, request_only=True)],
    )
    def post(self, request: Request) -> Response:
        body = serializers.ReferralWriteSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        registration, created = services.attach_referral(
            _user(request), body.validated_data["code"], client_ip=get_client_ip(request)
        )
        return Response(
            serializers.ReferralSerializer(registration).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class VisitView(APIView):
    @extend_schema(
        operation_id="ambassadors_visit_create",
        tags=[TAG],
        summary="Enregistrer une visite sur place",
        description=(
            "Ambassadeur actif, sur ses propres inscriptions. Pose le badge public « vérifié "
            "terrain » de la vitrine (`field_verified`). Une visite par jour ; la rejouer "
            "répond 200. La position n'est jamais publiée."
        ),
        request=serializers.VisitWriteSerializer,
        responses={
            200: serializers.VisitSerializer,
            201: serializers.VisitSerializer,
            400: _error("Position invalide (`validation_error`)."),
            401: _error("Non authentifié."),
            403: _error("`not_ambassador` ou `ambassador_inactive`."),
            404: _error("Inscription inconnue ou d'un autre ambassadeur."),
            409: _error("Vitrine fermée (`shop_closed`)."),
        },
    )
    def post(self, request: Request, registration_id: int) -> Response:
        profile = services.require_profile(_user(request))
        registration = selectors.registration_of(profile.pk, registration_id)
        if registration is None:
            raise NotFound
        body = serializers.VisitWriteSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        visit, created = services.record_field_visit(
            _user(request), registration.shop_id, location=body.validated_data.get("location")
        )
        return Response(
            serializers.VisitSerializer(visit).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )
