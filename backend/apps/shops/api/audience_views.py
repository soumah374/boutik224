"""Fréquentation d'une vitrine : enregistrement public, lecture par le propriétaire (BE-031)."""

from typing import Any

from django.http import Http404
from drf_spectacular.utils import OpenApiExample, OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.client_ip import get_client_ip
from apps.core.periods import DEFAULT_DAYS, MAX_DAYS, Period
from apps.core.throttling import DefaultRateThrottle

from .. import audience, selectors, services
from ..models import ShopDailyStat
from .views import TAG, _error, _shop_or_404, _user


class InteractionSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=ShopDailyStat.Kind.choices)


class StatsQuerySerializer(serializers.Serializer):
    days = serializers.IntegerField(min_value=1, max_value=MAX_DAYS, default=DEFAULT_DAYS)


class InteractionCountsSerializer(serializers.Serializer):
    view = serializers.IntegerField()
    call = serializers.IntegerField()
    whatsapp = serializers.IntegerField()


class DayCountsSerializer(InteractionCountsSerializer):
    day = serializers.DateField()


class ShopStatsSerializer(serializers.Serializer):
    to = serializers.DateField(source="last_day")
    totals = InteractionCountsSerializer()
    days = DayCountsSerializer(many=True)

    def get_fields(self) -> dict[str, Any]:
        # `from` est un mot réservé de Python.
        return {"from": serializers.DateField(source="first_day"), **super().get_fields()}


class AudienceThrottle(DefaultRateThrottle):
    """Compteur à part : signaler des vues ne consomme pas le budget de lecture des pages."""

    scope = "audience"


class ShopInteractionView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [AudienceThrottle]

    @extend_schema(
        operation_id="shops_interactions_create",
        tags=[TAG],
        summary="Signaler une vue ou un clic de contact",
        description=(
            "À appeler à l'affichage d'une vitrine (`view`) et au clic sur « Appeler » (`call`) ou "
            "« WhatsApp » (`whatsapp`). Un visiteur compte une fois par jour, par vitrine et par "
            "type ; le propriétaire ne compte pas. Répéter est sans effet. 202 ne garantit pas "
            "que la visite est comptée (plafond par adresse). Ne jamais bloquer l'écran sur "
            "cette réponse."
        ),
        request=InteractionSerializer,
        responses={
            202: None,
            400: _error("Type inconnu (`validation_error`)."),
            401: _error("Jeton présent mais invalide ou expiré."),
            404: _error("Vitrine inconnue ou non publique."),
            429: _error("Trop de demandes depuis cette adresse (`rate_limited`)."),
        },
        examples=[OpenApiExample("Vue", value={"kind": "view"}, request_only=True)],
    )
    def post(self, request: Request, shop_id: int) -> Response:
        shop = selectors.get_shop_row(shop_id)
        if shop is None or not shop.is_public:
            raise Http404
        body = InteractionSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        agent = str(request.META.get("HTTP_USER_AGENT", ""))
        visitor = audience.visitor_of(request.user, get_client_ip(request), agent)
        audience.record_interaction(shop, body.validated_data["kind"], visitor)
        return Response(status=status.HTTP_202_ACCEPTED)


class ShopStatsView(APIView):
    @extend_schema(
        operation_id="shops_stats_retrieve",
        tags=[TAG],
        summary="Fréquentation de ma vitrine",
        description=(
            "Propriétaire uniquement. Visiteurs différents par jour et par type, jusqu'à "
            "aujourd'hui compris ; `days` ne contient que les jours avec au moins une "
            "interaction. Les totaux additionnent les jours : un visiteur revenu un autre jour "
            "compte de nouveau. Chiffres indicatifs, mis à jour en une à deux minutes."
        ),
        parameters=[
            OpenApiParameter(
                "days",
                {"type": "integer", "minimum": 1, "maximum": 90, "default": 30},
                description="Durée en jours, aujourd'hui compris.",
            )
        ],
        responses={
            200: ShopStatsSerializer,
            400: _error("Durée hors limites (`validation_error`)."),
            401: _error("Non authentifié."),
            403: _error("Pas le propriétaire (`not_owner`)."),
            404: _error("Vitrine inconnue, ou non publique et vous n'en êtes pas le propriétaire."),
        },
    )
    def get(self, request: Request, shop_id: int) -> Response:
        shop = _shop_or_404(shop_id)
        services.ensure_can_manage(_user(request), shop)
        query = StatsQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        found = audience.audience_of(shop.pk, Period.last(query.validated_data["days"]))
        return Response(ShopStatsSerializer(found).data)
