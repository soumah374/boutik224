from drf_spectacular.utils import OpenApiExample, extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core import services

from .serializers import HealthSerializer


class HealthView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    pagination_class = None

    @extend_schema(
        operation_id="health",
        summary="État du service",
        description=(
            "Vérifie la base de données et Redis. 503 si une dépendance est indisponible. "
            "Obsolète : conservé à l'identique pour compatibilité ; les sondes d'infrastructure "
            "utilisent `/health/live/` et `/health/ready/` (hors contrat public)."
        ),
        deprecated=True,
        responses={200: HealthSerializer, 503: HealthSerializer},
        examples=[
            OpenApiExample(
                "Tout fonctionne",
                value={"status": "ok", "checks": {"database": "ok", "redis": "ok"}},
                response_only=True,
                status_codes=["200"],
            ),
            OpenApiExample(
                "Redis indisponible",
                value={"status": "degraded", "checks": {"database": "ok", "redis": "error"}},
                response_only=True,
                status_codes=["503"],
            ),
        ],
    )
    def get(self, request: Request) -> Response:
        checks = services.check_health()
        healthy = all(v == "ok" for v in checks.values())
        return Response(
            {"status": "ok" if healthy else "degraded", "checks": checks},
            status=status.HTTP_200_OK if healthy else status.HTTP_503_SERVICE_UNAVAILABLE,
        )


class LiveView(APIView):
    throttle_classes: list = []  # sondes d'infrastructure : jamais limitées
    """Liveness : le processus répond. Aucune dépendance externe n'est interrogée."""

    authentication_classes: list = []
    permission_classes = [AllowAny]
    pagination_class = None

    @extend_schema(exclude=True)
    def get(self, request: Request) -> Response:
        return Response({"status": "ok"}, headers={"Cache-Control": "no-store"})


class ReadyView(APIView):
    throttle_classes: list = []  # sondes d'infrastructure : jamais limitées
    """Readiness : base de données, Redis et bus de messages joignables."""

    authentication_classes: list = []
    permission_classes = [AllowAny]
    pagination_class = None

    @extend_schema(exclude=True)
    def get(self, request: Request) -> Response:
        checks = services.check_readiness()
        healthy = all(v == "ok" for v in checks.values())
        return Response(
            {"status": "ok" if healthy else "degraded", "checks": checks},
            status=status.HTTP_200_OK if healthy else status.HTTP_503_SERVICE_UNAVAILABLE,
            headers={"Cache-Control": "no-store"},
        )
