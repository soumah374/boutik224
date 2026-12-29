"""GET /api/v1/search/ (BE-030). Vue mince : lecture dans `selectors.py`."""

from dataclasses import asdict
from typing import Any

from django.utils import timezone
from drf_spectacular.utils import (
    OpenApiExample,
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
)
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.utils.urls import replace_query_param
from rest_framework.views import APIView

from apps.core.api.schema_hooks import ERROR_REF
from apps.listings import listing_services
from apps.shops import services as shop_services

from .. import selectors
from . import cursor as cursors
from .serializers import SearchPageSerializer, SearchQuerySerializer, SearchResultSerializer

PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


def _page_size(raw: str | None) -> int:
    """Même règle que les autres listes : 20 par défaut ou si illisible, plafonné à 100."""
    if raw is None or not raw.isascii() or not raw.isdigit() or len(raw) > 6 or int(raw) == 0:
        return PAGE_SIZE
    return min(int(raw), MAX_PAGE_SIZE)


def _cards(hits: list[selectors.Hit]) -> list[dict[str, Any]]:
    """Cartes dans l'ordre des résultats, en un nombre fixe de requêtes. Une annonce retirée entre
    la recherche et cette lecture est omise."""
    listings = listing_services.public_cards([hit.position.listing_id for hit in hits])
    shops = shop_services.shop_summaries([card.shop_id for card in listings.values()])
    results = []
    for hit in hits:
        card = listings.get(hit.position.listing_id)
        if card is None:
            continue
        results.append(
            {
                "id": card.id,
                "kind": card.kind,
                "title": card.title,
                "price": card.price,
                "category": None
                if card.category is None
                else {"code": card.category[0], "name": card.category[1]},
                "shop": asdict(shops[card.shop_id]),
                "images": card.images,
                "published_at": card.published_at,
                "distance_m": hit.distance_m,
                "is_boosted": hit.is_boosted,
            }
        )
    return results


class SearchView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="search_listings",
        tags=["Recherche"],
        summary="Rechercher des annonces",
        description=(
            "Public. Seules les annonces publiées ou boostées d'une vitrine active. La position "
            "d'une vitrine est la sienne ou, à défaut, le centre de son quartier. `sort` : "
            "`distance` (position obligatoire), `rating` (note puis nombre d'avis), `recent`, "
            "`price_asc`, `price_desc` (« sur devis » en dernier). Les valeurs absentes sont "
            "toujours en dernier. Les annonces boostées viennent en tête quand la recherche porte "
            "sur leur zone : la commune filtrée, sinon la plus proche de la position. Envoyer "
            "`lat` et `lng` arrondis à 3 décimales suffit. Pagination : suivre `next` (20 par "
            "défaut, `limit` jusqu'à 100) ; un curseur vaut 24 h et pour le même tri."
        ),
        parameters=[
            SearchQuerySerializer,
            OpenApiParameter("cursor", str, description="Valeur opaque reprise de `next`."),
            OpenApiParameter("limit", int, description="Taille de page : 20, au plus 100."),
        ],
        responses={
            200: SearchPageSerializer,
            400: OpenApiResponse(
                description="Paramètre invalide (`validation_error`).",
                response={"$ref": ERROR_REF},
            ),
            404: OpenApiResponse(
                description="Curseur invalide ou périmé (`not_found`).",
                response={"$ref": ERROR_REF},
            ),
        },
        examples=[
            OpenApiExample(
                "Page",
                value={
                    "next": None,
                    "results": [
                        {
                            "id": 42,
                            "kind": "service",
                            "title": "Électricien à domicile",
                            "price": None,
                            "category": None,
                            "shop": {
                                "id": 7,
                                "name": "Atelier Sékou",
                                "quartier": {"code": "kaloum-almamya", "name": "Almamya"},
                                "commune": {"code": "kaloum", "name": "Kaloum"},
                                "trades": ["electricite-batiment"],
                                "rating_average": 4.5,
                                "rating_count": 12,
                            },
                            "images": {},
                            "published_at": "2026-12-20T10:15:00Z",
                            "distance_m": 600,
                            "is_boosted": False,
                        }
                    ],
                },
                response_only=True,
            )
        ],
    )
    def get(self, request: Request) -> Response:
        query = SearchQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        criteria: selectors.Criteria = query.validated_data
        at, after = timezone.now(), None
        if "cursor" in request.query_params:
            at, after = cursors.decode(request.query_params["cursor"], criteria.sort, at)
        size = _page_size(request.query_params.get("limit"))
        hits = selectors.search(criteria, at=at, after=after, limit=size + 1)
        next_url = None
        if len(hits) > size:
            hits = hits[:size]
            next_url = replace_query_param(
                request.build_absolute_uri(),
                "cursor",
                cursors.encode(criteria.sort, at, hits[-1].position),
            )
        results = SearchResultSerializer(_cards(hits), many=True).data
        return Response({"next": next_url, "results": results})
