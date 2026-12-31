"""Tableau de bord administrateur (BE-066, F-104). Administrateurs seulement."""

from drf_spectacular.utils import OpenApiExample, OpenApiParameter, extend_schema
from rest_framework.request import Request
from rest_framework.response import Response

from apps.core.api.periods import PeriodQuerySerializer
from apps.core.periods import DEFAULT_DAYS, MAX_DAYS

from ..dashboard_selectors import dashboard
from .admin_base import DENIED, AdminView, error_response
from .dashboard_serializers import AdminDashboardSerializer

_EXAMPLE = {
    "period": {
        "from": "2026-12-02",
        "to": "2026-12-31",
        "signups": {"total": 120, "client": 104, "pro": 14, "ambassador": 2},
        "active_pros": 42,
        "retention": 0.7632,
        "reviews": 61,
        "review_average": 4.38,
        "revenue": {"collected": 850_000, "refunded": 50_000, "net": 800_000},
        "sms": {"sent": 1_930, "cost": 482_500, "providers_without_price": []},
    },
    "previous": {
        "from": "2026-11-02",
        "to": "2026-12-01",
        "signups": {"total": 90, "client": 81, "pro": 9, "ambassador": 0},
        "active_pros": 38,
        "retention": None,
        "reviews": 0,
        "review_average": None,
        "revenue": {"collected": 0, "refunded": 0, "net": 0},
        "sms": {"sent": 1_410, "cost": None, "providers_without_price": ["operator"]},
    },
    "active_shops": 57,
    "refunds_due": 25_000,
}


class AdminDashboardView(AdminView):
    @extend_schema(
        operation_id="backoffice_dashboard_retrieve",
        tags=["Tableau de bord administrateur"],
        summary="Indicateurs de la plateforme",
        description=(
            "Administrateurs seuls. Chiffres de la période (aujourd'hui compris, jours UTC comme "
            "à Conakry) et de la précédente, en un seul appel, sans aucune donnée personnelle. "
            "Montants en GNF. Réponse `Cache-Control: private, no-store`."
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
            200: AdminDashboardSerializer,
            400: error_response("Durée hors limites (`validation_error`)."),
            **DENIED,
        },
        examples=[
            OpenApiExample("Trente jours", value=_EXAMPLE, response_only=True, status_codes=["200"])
        ],
    )
    def get(self, request: Request) -> Response:
        query = PeriodQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        response = Response(AdminDashboardSerializer(dashboard(query.validated_data["days"])).data)
        response["Cache-Control"] = "private, no-store"
        return response
