"""Galerie de réalisations (BE-022, F-11). Vues minces : la logique est dans `services.py`."""

from typing import Any, cast

from django.http import Http404
from drf_spectacular.utils import (
    OpenApiExample,
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
)
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.core.api.schema_hooks import ERROR_REF
from apps.core.pagination import DefaultCursorPagination

from .. import selectors, services
from ..errors import MediaUnknownError
from ..models import MAX_REALIZATIONS, Shop, ShopRealization
from . import serializers

TAG = "Vitrines"
_MEDIA_URL = "https://media.boutik224.example/media/5b0c1f5e-8f3b-4c1e-9d6a-2f4f7e0a1b11"
_ITEM_EXAMPLE = {
    "id": 12,
    "caption": "Robe de mariée en bazin",
    "position": 0,
    "images": {
        "200": {"url": f"{_MEDIA_URL}/200.webp", "width": 200, "height": 150},
        "600": {"url": f"{_MEDIA_URL}/600.webp", "width": 600, "height": 450},
        "1200": {"url": f"{_MEDIA_URL}/1200.webp", "width": 1200, "height": 900},
    },
}


class RealizationPagination(DefaultCursorPagination):
    """Une seule page suffit : la galerie est bornée à 30 éléments."""

    ordering = ("position", "id")  # type: ignore[assignment]
    page_size = MAX_REALIZATIONS
    max_page_size = MAX_REALIZATIONS
    schema_example_url = "http://api.example.org/api/v1/shops/7/realizations/"


def _error(description: str) -> OpenApiResponse:
    return OpenApiResponse(description=description, response={"$ref": ERROR_REF})


def _error_example(name: str, code: str, message: str, status_code: str, **details: Any) -> Any:
    return OpenApiExample(
        name,
        value={"code": code, "message": message, "details": details},
        response_only=True,
        status_codes=[status_code],
    )


_PUBLISH_403 = _error(
    "Pas le propriétaire (`not_owner`), ou compte qui n'est plus professionnel "
    "(`not_professional`, `details.reason` : `removed_by_admin`, `ambassador`, `team` ou "
    "`client`)."
)


def _user(request: Request) -> User:
    return cast(User, request.user)


def _shop_or_404(shop_id: int) -> Shop:
    shop = selectors.get_shop_row(shop_id)
    if shop is None:
        raise Http404
    return shop


def _represent(realization: ShopRealization, missing: Exception | None = None) -> dict[str, Any]:
    """Une réalisation ; son média a pu être purgé entre l'écriture et la réponse."""
    items = serializers.serialize_realizations([realization])
    if not items:
        raise missing or Http404
    return items[0]


class ShopRealizationListView(APIView):
    pagination_class = RealizationPagination  # lu aussi par le générateur de schéma

    def get_permissions(self) -> list[Any]:
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [AllowAny()]
        return [IsAuthenticated()]

    @extend_schema(
        operation_id="shops_realizations_list",
        tags=[TAG],
        summary="Galerie de réalisations d'une vitrine",
        description=(
            "Publique pour une vitrine `active` ; sinon visible de son seul propriétaire (404 "
            "pour les autres). Triée par `position`. 30 éléments au plus : tout tient dans la "
            "première page. `images` donne, par largeur maximale, l'adresse et la taille réelle "
            "de chaque miniature (jamais agrandie)."
        ),
        parameters=[
            OpenApiParameter("cursor", str, description="Curseur de page."),
            OpenApiParameter(
                "limit", int, description="Taille de page (30 par défaut et au plus)."
            ),
        ],
        responses={
            200: serializers.RealizationSerializer(many=True),
            404: _error("Vitrine inconnue ou non publique."),
        },
        examples=[OpenApiExample("Réalisation", value=_ITEM_EXAMPLE, response_only=True)],
    )
    def get(self, request: Request, shop_id: int) -> Response:
        shop = _shop_or_404(shop_id)
        is_owner = request.user.is_authenticated and shop.owner_id == request.user.pk
        if not shop.is_public and not is_owner:
            raise Http404
        paginator = self.pagination_class()
        page = paginator.paginate_queryset(selectors.realizations_of(shop.pk), request, view=self)
        return paginator.get_paginated_response(
            serializers.serialize_realizations(list(page or []))
        )

    @extend_schema(
        operation_id="shops_realizations_create",
        tags=[TAG],
        summary="Ajouter une réalisation à ma galerie",
        description=(
            "Propriétaire professionnel uniquement. `media_id` : un de ses médias à l'état "
            "`ready` (envoi : `POST /media/upload-url/`, puis `complete`, puis attendre "
            "`ready`). La réalisation "
            "est placée en fin de galerie. Rejouer la même demande (même média, même légende) "
            "renvoie 200 sans doublon. 30 réalisations au plus."
        ),
        request=serializers.RealizationCreateSerializer,
        responses={
            200: serializers.RealizationSerializer,
            201: serializers.RealizationSerializer,
            400: _error("Saisie invalide (`validation_error`) ou galerie complète."),
            401: _error("Non authentifié."),
            403: _PUBLISH_403,
            404: _error("Vitrine (`not_found`) ou média (`media_not_found`) introuvable."),
            409: _error(
                "Média en traitement (`media_not_ready`), déjà dans la galerie "
                "(`media_already_used`) ou vitrine fermée (`invalid_transition`)."
            ),
            422: _error("Image refusée au traitement (`media_failed`)."),
        },
        examples=[
            OpenApiExample(
                "Requête",
                value={
                    "media_id": "5b0c1f5e-8f3b-4c1e-9d6a-2f4f7e0a1b11",
                    "caption": "Robe de mariée en bazin",
                },
                request_only=True,
            ),
            OpenApiExample(
                "Réalisation", value=_ITEM_EXAMPLE, response_only=True, status_codes=["201"]
            ),
            _error_example(
                "Galerie complète", "realization_limit", "La galerie est complète.", "400", max=30
            ),
            _error_example(
                "Média en traitement",
                "media_not_ready",
                "L'image est encore en cours de traitement.",
                "409",
                status="uploaded",
            ),
        ],
    )
    def post(self, request: Request, shop_id: int) -> Response:
        shop = _shop_or_404(shop_id)
        # Accès d'abord : un tiers ne doit rien apprendre, même avec un corps invalide.
        services.ensure_can_manage(_user(request), shop)
        body = serializers.RealizationCreateSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        realization, created = services.add_realization(_user(request), shop, **body.validated_data)
        return Response(
            _represent(realization, missing=MediaUnknownError()),
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


_OWNER_ERRORS = {
    401: _error("Non authentifié."),
    403: _error("Pas le propriétaire (`not_owner`)."),
    404: _error("Vitrine ou réalisation introuvable."),
}
_CLOSED_ERROR = _error("Vitrine fermée (`invalid_transition`).")


class ShopRealizationDetailView(APIView):
    @extend_schema(
        operation_id="shops_realizations_partial_update",
        tags=[TAG],
        summary="Modifier la légende d'une réalisation",
        request=serializers.RealizationUpdateSerializer,
        responses={
            200: serializers.RealizationSerializer,
            400: _error("Saisie invalide (`validation_error`)."),
            409: _CLOSED_ERROR,
            **_OWNER_ERRORS,
            403: _PUBLISH_403,
        },
        examples=[
            OpenApiExample("Requête", value={"caption": "Porte sculptée"}, request_only=True),
            OpenApiExample(
                "Réalisation", value=_ITEM_EXAMPLE, response_only=True, status_codes=["200"]
            ),
        ],
    )
    def patch(self, request: Request, shop_id: int, realization_id: int) -> Response:
        shop = _shop_or_404(shop_id)
        services.ensure_can_manage(_user(request), shop)
        body = serializers.RealizationUpdateSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        realization = services.update_realization_caption(
            _user(request), shop, realization_id, body.validated_data["caption"]
        )
        if realization is None:
            raise Http404
        return Response(_represent(realization))

    @extend_schema(
        operation_id="shops_realizations_delete",
        tags=[TAG],
        summary="Retirer une réalisation de ma galerie",
        description=(
            "Les positions suivantes sont resserrées. Le média peut être rajouté pendant "
            "7 jours ; s'il ne sert plus nulle part, il est ensuite supprimé. Possible même "
            "sur une vitrine fermée."
        ),
        responses={204: None, **_OWNER_ERRORS},
    )
    def delete(self, request: Request, shop_id: int, realization_id: int) -> Response:
        shop = _shop_or_404(shop_id)
        if not services.remove_realization(_user(request), shop, realization_id):
            raise Http404
        return Response(status=status.HTTP_204_NO_CONTENT)


class ShopRealizationOrderView(APIView):
    @extend_schema(
        operation_id="shops_realizations_order",
        tags=[TAG],
        summary="Réordonner ma galerie",
        description=(
            "`ids` contient TOUTES les réalisations, une fois chacune, dans le nouvel ordre. "
            "Sinon 400 `invalid_order` (`details` : `missing`, `unknown`, `duplicates`) et rien "
            "ne change : relire la galerie puis recommencer."
        ),
        request=serializers.RealizationOrderSerializer,
        responses={
            200: serializers.RealizationOrderResponseSerializer,
            400: _error("Ordre incomplet ou invalide (`invalid_order`, `validation_error`)."),
            409: _CLOSED_ERROR,
            **_OWNER_ERRORS,
        },
        examples=[
            OpenApiExample("Requête", value={"ids": [14, 12, 13]}, request_only=True),
            OpenApiExample(
                "Galerie",
                value={"results": [_ITEM_EXAMPLE]},
                response_only=True,
                status_codes=["200"],
            ),
            _error_example(
                "Liste périmée",
                "invalid_order",
                "La liste doit contenir chaque réalisation de la galerie, une seule fois.",
                "400",
                missing=[15],
                unknown=[],
                duplicates=[],
            ),
        ],
    )
    def put(self, request: Request, shop_id: int) -> Response:
        shop = _shop_or_404(shop_id)
        services.ensure_can_manage(_user(request), shop)
        body = serializers.RealizationOrderSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        ordered = services.reorder_realizations(_user(request), shop, body.validated_data["ids"])
        return Response({"results": serializers.serialize_realizations(ordered)})
