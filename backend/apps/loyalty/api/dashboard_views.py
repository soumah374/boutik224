"""Tableau de bord du professionnel (BE-060)."""

from typing import Any, cast

from drf_spectacular.utils import OpenApiExample, OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.core.periods import DEFAULT_DAYS, MAX_DAYS

from ..dashboard_selectors import dashboard
from .schema import _HIDDEN, _NOT_OWNER, _error

TAG = "Tableau de bord"


class DashboardQuerySerializer(serializers.Serializer):
    days = serializers.IntegerField(min_value=1, max_value=MAX_DAYS, default=DEFAULT_DAYS)


class FiguresSerializer(serializers.Serializer):
    to = serializers.DateField(source="period.last_day")
    view = serializers.IntegerField(help_text="Visiteurs différents par jour, additionnés.")
    call = serializers.IntegerField(help_text="Clics « Appeler », comptés comme les vues.")
    whatsapp = serializers.IntegerField(help_text="Clics « WhatsApp », comptés comme les vues.")
    transactions = serializers.IntegerField(
        help_text="Passages confirmés pendant la période, hors passages annulés."
    )
    reviews = serializers.IntegerField(
        help_text="Avis donnés pendant la période et toujours affichés."
    )
    review_average = serializers.FloatField(
        allow_null=True, help_text="Moyenne de ces avis ; `null` sans avis."
    )
    loyal_customers = serializers.IntegerField(
        allow_null=True,
        help_text=(
            "Clients avec au moins deux passages crédités sur leur carte à la fin de la période, "
            "dont un pendant celle-ci. `null` sans programme de fidélité."
        ),
    )

    def get_fields(self) -> dict[str, Any]:
        # `from` est un mot réservé de Python.
        return {"from": serializers.DateField(source="period.first_day"), **super().get_fields()}


class DashboardSerializer(serializers.Serializer):
    period = FiguresSerializer()
    previous = FiguresSerializer(help_text="Période de même longueur qui précède.")
    rating_average = serializers.FloatField(
        allow_null=True, help_text="Note actuelle de la vitrine ; `null` sans avis."
    )
    rating_count = serializers.IntegerField(help_text="Avis comptés dans la note actuelle.")


_EXAMPLE = {
    "period": {
        "from": "2026-12-02",
        "to": "2026-12-31",
        "view": 240,
        "call": 31,
        "whatsapp": 18,
        "transactions": 42,
        "reviews": 6,
        "review_average": 4.5,
        "loyal_customers": 11,
    },
    "previous": {
        "from": "2026-11-02",
        "to": "2026-12-01",
        "view": 180,
        "call": 22,
        "whatsapp": 9,
        "transactions": 35,
        "reviews": 0,
        "review_average": None,
        "loyal_customers": 8,
    },
    "rating_average": 4.6,
    "rating_count": 27,
}


class DashboardView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="shops_dashboard_retrieve",
        tags=[TAG],
        summary="Mon tableau de bord",
        description=(
            "Propriétaire seul. Chiffres de la période (aujourd'hui compris, jours UTC comme à "
            "Conakry) et de la précédente, en un seul appel. La fréquentation a une à deux "
            "minutes de retard, les clients fidèles quelques secondes. Aucun client n'est "
            "désigné. Réponse `Cache-Control: private, no-store`."
        ),
        parameters=[
            OpenApiParameter(
                "days",
                {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": MAX_DAYS,
                    "default": DEFAULT_DAYS,
                },
                description="Durée de la période en jours.",
            )
        ],
        responses={
            200: DashboardSerializer,
            400: _error("Durée hors limites (`validation_error`)."),
            401: _error("Non authentifié."),
            403: _NOT_OWNER,
            404: _error(f"{_HIDDEN}."),
        },
        examples=[
            OpenApiExample("Trente jours", value=_EXAMPLE, response_only=True, status_codes=["200"])
        ],
    )
    def get(self, request: Request, shop_id: int) -> Response:
        user = cast(User, request.user)
        query = DashboardQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        found = dashboard(user, shop_id, query.validated_data["days"])
        response = Response(DashboardSerializer(found).data)
        response["Cache-Control"] = "private, no-store"
        return response
