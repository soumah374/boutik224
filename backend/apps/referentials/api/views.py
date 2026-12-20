from collections.abc import Callable
from typing import Any

from django.conf import settings
from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from .. import services
from . import serializers

_NOT_MODIFIED = OpenApiResponse(description="Contenu inchangé (en-tête If-None-Match valide).")
_TAG = "Référentiels"


class CachedReferenceView(APIView):
    """Liste publique en lecture seule, servie depuis le cache avec ETag et Cache-Control."""

    authentication_classes: list = []
    permission_classes = [AllowAny]
    pagination_class = None
    payload: Callable[[], dict[str, Any]]

    def get(self, request: Request) -> Response:
        entry = type(self).payload()
        headers = {
            "ETag": entry["etag"],
            "Cache-Control": f"public, max-age={settings.REFERENTIALS_CACHE_TTL}",
        }
        if _etag_matches(request, entry["etag"]):
            return Response(status=status.HTTP_304_NOT_MODIFIED, headers=headers)
        return Response(entry["data"], headers=headers)


def _etag_matches(request: Request, etag: str) -> bool:
    header = request.headers.get("If-None-Match", "")
    candidates = {c.strip().removeprefix("W/") for c in header.split(",")}
    return etag in candidates or "*" in candidates


class CommuneListView(CachedReferenceView):
    payload = staticmethod(services.communes_payload)

    @extend_schema(
        operation_id="ref_communes_list",
        tags=[_TAG],
        summary="Communes de Conakry et leurs quartiers",
        description=(
            "Liste non paginée des communes actives, avec leurs quartiers imbriqués et leurs "
            "centroïdes (WGS84). Triée par ordre d'affichage. Mise en cache côté serveur ; "
            "`ETag` et `Cache-Control` permettent la revalidation (304). Données géographiques "
            "approximatives, en attente de validation par le métier."
        ),
        responses={200: serializers.CommuneSerializer(many=True), 304: _NOT_MODIFIED},
        examples=[
            OpenApiExample(
                "Extrait",
                value=[
                    {
                        "code": "kaloum",
                        "name": "Kaloum",
                        "centroid": {"lat": 9.509, "lng": -13.712},
                        "quartiers": [
                            {
                                "code": "kaloum-almamya",
                                "name": "Almamya",
                                "centroid": {"lat": 9.512, "lng": -13.708},
                            }
                        ],
                    }
                ],
                response_only=True,
                status_codes=["200"],
            )
        ],
    )
    def get(self, request: Request) -> Response:
        return super().get(request)


class CategoryListView(CachedReferenceView):
    payload = staticmethod(services.categories_payload)

    @extend_schema(
        operation_id="ref_categories_list",
        tags=[_TAG],
        summary="Catégories de produits",
        description=(
            "Arbre à deux niveaux des catégories actives (racines et sous-catégories), non "
            "paginé, trié par ordre d'affichage. Mis en cache (ETag / Cache-Control)."
        ),
        responses={200: serializers.CategorySerializer(many=True), 304: _NOT_MODIFIED},
        examples=[
            OpenApiExample(
                "Extrait",
                value=[
                    {
                        "code": "alimentation",
                        "name": "Alimentation",
                        "children": [{"code": "boissons", "name": "Boissons"}],
                    }
                ],
                response_only=True,
                status_codes=["200"],
            )
        ],
    )
    def get(self, request: Request) -> Response:
        return super().get(request)


class TradeListView(CachedReferenceView):
    payload = staticmethod(services.trades_payload)

    @extend_schema(
        operation_id="ref_trades_list",
        tags=[_TAG],
        summary="Métiers",
        description=(
            "Liste non paginée des métiers actifs, triée par ordre d'affichage. Mise en cache."
        ),
        responses={200: serializers.TradeSerializer(many=True), 304: _NOT_MODIFIED},
        examples=[
            OpenApiExample(
                "Extrait",
                value=[{"code": "couture", "name": "Couture et stylisme"}],
                response_only=True,
                status_codes=["200"],
            )
        ],
    )
    def get(self, request: Request) -> Response:
        return super().get(request)
