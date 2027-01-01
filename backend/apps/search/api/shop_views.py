"""GET /api/v1/search/shops/ (BE-076). Vue mince : lecture dans `apps.shops`."""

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
from apps.core.log_filters import mask_phone_numbers
from apps.shops import services as shop_services

from .. import selectors
from . import cursor as cursors
from .shop_serializers import ShopCardPageSerializer, ShopCardSerializer, ShopQuerySerializer
from .views import page_size

# Le curseur ne sert que la liste dont il vient, comme un tri de `/search/`.
_BY_NAME, _RECENT = "shops:name", "shops:recent"


def _cards(shop_ids: list[int]) -> list[dict[str, Any]]:
    """Cartes dans l'ordre des résultats ; une vitrine retirée entre-temps est omise. Un numéro
    écrit dans un nom est masqué : le contact reste sur la page de la vitrine."""
    found = shop_services.public_shop_cards(shop_ids)
    cards = []
    for shop_id in shop_ids:
        if shop_id not in found:
            continue
        summary, images = found[shop_id]
        cards.append(
            {**asdict(summary), "name": mask_phone_numbers(summary.name), "images": images}
        )
    return cards


class ShopSearchView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="search_shops",
        tags=["Recherche"],
        summary="Rechercher des vitrines par nom",
        description=(
            "Public. Seules les vitrines en ligne. Accents, casse, apostrophes, traits d'union et "
            "ponctuation sont ignorés ; un début de mot suffit ; à partir de quatre lettres, une "
            "petite faute de frappe est tolérée. « Chez », « Le », « La »... sont facultatifs. "
            "Ordre : nom exact, début du nom, autres noms contenant tous les mots, noms "
            "ressemblants ; à rang égal, le nom le plus proche de la saisie, puis la vitrine la "
            "plus récemment inscrite. Sans `q`, les dernières vitrines mises en ligne d'abord. "
            "Aucun boost n'agit sur cet ordre. Pagination : suivre `next` (20 par défaut, `limit` "
            "jusqu'à 100) ; un curseur vaut 24 h."
        ),
        parameters=[
            ShopQuerySerializer,
            OpenApiParameter("cursor", str, description="Valeur opaque reprise de `next`."),
            OpenApiParameter("limit", int, description="Taille de page : 20, au plus 100."),
        ],
        responses={
            200: ShopCardPageSerializer,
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
                            "id": 7,
                            "name": "Chez Fatou",
                            "trades": ["couture"],
                            "quartier": {"code": "kaloum-almamya", "name": "Almamya"},
                            "commune": {"code": "kaloum", "name": "Kaloum"},
                            "images": {},
                            "rating_average": 4.5,
                            "rating_count": 12,
                        }
                    ],
                },
                response_only=True,
            ),
            OpenApiExample(
                "Saisie trop courte",
                value={
                    "code": "validation_error",
                    "message": "Données invalides.",
                    "details": {"q": ["Au moins 2 lettres ou chiffres."]},
                },
                response_only=True,
                status_codes=["400"],
            ),
        ],
    )
    def get(self, request: Request) -> Response:
        query = ShopQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        criteria = query.validated_data
        key = criteria.get("q", "")
        listing = _BY_NAME if key else _RECENT
        at, after = timezone.now(), None
        if "cursor" in request.query_params:
            at, place = cursors.decode(request.query_params["cursor"], listing, at)
            after = (place.rank, place.key, place.listing_id)
        size = page_size(request.query_params.get("limit"))
        rows = shop_services.search_public_shops(
            key=key,
            trade=criteria.get("trade"),
            commune_id=criteria.get("commune"),
            quartier_id=criteria.get("quartier"),
            after=after,
            limit=size + 1,
        )
        next_url = None
        if len(rows) > size:
            rows = rows[:size]
            next_url = replace_query_param(
                request.build_absolute_uri(),
                "cursor",
                cursors.encode(listing, at, selectors.Position(*rows[-1])),
            )
        results = ShopCardSerializer(_cards([row[2] for row in rows]), many=True).data
        return Response({"next": next_url, "results": results})
