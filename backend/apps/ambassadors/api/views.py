from typing import cast

from drf_spectacular.utils import (
    OpenApiExample,
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
)
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.generics import ListAPIView
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.core.api.schema_hooks import ERROR_REF
from apps.core.client_ip import get_client_ip
from apps.core.pagination import DefaultCursorPagination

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
            "Ambassadeur actif, sur ses propres inscriptions, à 500 m au plus de la position "
            "enregistrée de la vitrine (preuve de présence) : sinon rien n'est enregistré, ni "
            "badge ni commission, et l'on peut réessayer. Après 5 refus pour distance en 24 h sur "
            "une inscription, tout nouvel essai répond 429 (`Retry-After`), même sur place. Pose "
            "le badge public « vérifié terrain » (`field_verified`), sauf si l'équipe l'a retiré : "
            "elle seule peut alors le rendre. Une visite par jour ; rejouer une visite "
            "enregistrée répond 200 et ne change "
            "rien, d'où que l'on soit. La position n'est jamais publiée."
        ),
        request=serializers.VisitWriteSerializer,
        responses={
            200: serializers.VisitSerializer,
            201: serializers.VisitSerializer,
            400: _error("Position absente ou invalide (`validation_error`)."),
            401: _error("Non authentifié."),
            403: _error("`not_ambassador` ou `ambassador_inactive`."),
            404: _error("Inscription inconnue ou d'un autre ambassadeur."),
            409: _error(
                "Vitrine fermée (`shop_closed`), sans quartier (`shop_place_required`) ou sans "
                "position (`shop_location_required` : le professionnel doit d'abord "
                "l'enregistrer), ou ambassadeur trop loin (`visit_too_far`)."
            ),
            429: _error(
                "Trop de visites refusées pour distance sur cette inscription, ou trop de "
                "requêtes (`rate_limited`) ; attendre `Retry-After` secondes."
            ),
        },
        examples=[
            OpenApiExample(
                "Requête",
                value={"location": {"lat": 9.5092, "lng": -13.7122}},
                request_only=True,
            ),
            OpenApiExample(
                "Trop loin",
                value={
                    "code": "visit_too_far",
                    "message": "Vous êtes trop loin de la boutique : la visite se fait sur place.",
                    "details": {},
                },
                response_only=True,
                status_codes=["409"],
            ),
        ],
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


_NOT_AMBASSADOR = "Compte sans profil d'ambassadeur (`not_ambassador`)."
_LIST_RESPONSES = {401: _error("Non authentifié."), 403: _error(_NOT_AMBASSADOR)}
_PAGE_PARAMETERS = [
    OpenApiParameter("cursor", str, description="Curseur de page."),
    OpenApiParameter("limit", int, description="Taille de page (20, 100 au plus)."),
]


class RegistrationPagination(DefaultCursorPagination):
    schema_example_url = "http://api.example.org/api/v1/ambassadors/me/registrations/"


class CommissionPagination(DefaultCursorPagination):
    schema_example_url = "http://api.example.org/api/v1/ambassadors/me/commissions/"


class MyProfileView(APIView):
    @extend_schema(
        operation_id="ambassadors_me",
        tags=[TAG],
        summary="Mon code d'ambassadeur",
        responses={200: serializers.AmbassadorProfileSerializer, **_LIST_RESPONSES},
    )
    def get(self, request: Request) -> Response:
        profile = services.require_profile(_user(request))
        return Response(serializers.AmbassadorProfileSerializer(profile).data)


class MyRegistrationsView(ListAPIView):
    serializer_class = serializers.RegistrationSerializer
    pagination_class = RegistrationPagination

    @extend_schema(
        operation_id="ambassadors_registrations_list",
        tags=[TAG],
        summary="Les vitrines que j'ai inscrites",
        description=(
            "Les plus récentes d'abord, avec leur état et la commission éventuelle : due quand la "
            "vitrine est active et que vous l'avez visitée."
        ),
        parameters=_PAGE_PARAMETERS,
        responses={200: serializers.RegistrationSerializer(many=True), **_LIST_RESPONSES},
    )
    def get(self, request: Request) -> Response:
        profile = services.require_profile(_user(request))
        page = self.paginate_queryset(selectors.registrations_of(profile.pk)) or []
        return self.get_paginated_response(serializers.serialize_registrations(page))


class MyCommissionsView(ListAPIView):
    serializer_class = serializers.CommissionSerializer
    pagination_class = CommissionPagination

    @extend_schema(
        operation_id="ambassadors_commissions_list",
        tags=[TAG],
        summary="Mes commissions",
        parameters=_PAGE_PARAMETERS,
        responses={200: serializers.CommissionSerializer(many=True), **_LIST_RESPONSES},
    )
    def get(self, request: Request) -> Response:
        profile = services.require_profile(_user(request))
        page = self.paginate_queryset(selectors.commissions_of(profile.pk))
        return self.get_paginated_response(serializers.CommissionSerializer(page, many=True).data)
