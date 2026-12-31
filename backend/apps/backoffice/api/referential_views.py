"""Référentiels vus et modifiés par l'équipe (BE-062). Administrateurs seulement."""

from dataclasses import dataclass
from typing import Any

from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers as drf
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.pagination import DefaultCursorPagination
from apps.referentials import selectors as referential_selectors
from apps.referentials import write_services

from .. import referential_services
from . import referential_serializers as serializers
from .admin_base import DENIED, AdminView, actor_of, error_response

TAG = "Référentiels (back-office)"


@dataclass(frozen=True)
class Resource:
    kind: str
    plural: str
    label: str
    item: type[drf.Serializer]
    create: type[drf.Serializer]
    update: type[drf.Serializer]
    filters: type[drf.Serializer] = serializers.ActiveFilterSerializer


RESOURCES = (
    Resource(
        "commune",
        "communes",
        "commune",
        serializers.CommuneItemSerializer,
        serializers.CommuneCreateSerializer,
        serializers.CommuneUpdateSerializer,
    ),
    Resource(
        "quartier",
        "quartiers",
        "quartier",
        serializers.QuartierItemSerializer,
        serializers.QuartierCreateSerializer,
        serializers.QuartierUpdateSerializer,
        serializers.QuartierFilterSerializer,
    ),
    Resource(
        "category",
        "categories",
        "catégorie",
        serializers.CategoryItemSerializer,
        serializers.CategoryCreateSerializer,
        serializers.CategoryUpdateSerializer,
        serializers.CategoryFilterSerializer,
    ),
    Resource(
        "trade",
        "trades",
        "métier",
        serializers.TradeItemSerializer,
        serializers.TradeCreateSerializer,
        serializers.TradeUpdateSerializer,
    ),
)

_NOT_FOUND = error_response("Élément inconnu (`not_found`).")
_INVALID = error_response("Champ invalide, inconnu ou non modifiable (`validation_error`).")


def _data(resource: Resource, item: Any) -> Any:
    return resource.item(write_services.snapshot(item)).data


def _list_view(resource: Resource) -> type[APIView]:
    class ListView(AdminView):
        @extend_schema(
            operation_id=f"backoffice_{resource.plural}_list",
            tags=[TAG],
            summary=f"Lister : {resource.label}, inactifs compris",
            description="Liste non paginée, par ordre d'affichage.",
            parameters=[resource.filters],
            responses={
                200: inline_serializer(
                    f"{resource.item.__name__.removesuffix('Serializer')}List",
                    {"results": resource.item(many=True)},
                ),
                400: error_response("Filtre invalide (`validation_error`)."),
                **DENIED,
            },
        )
        def get(self, request: Request) -> Response:
            query = resource.filters(data=request.query_params.dict())
            query.is_valid(raise_exception=True)
            chosen = dict(query.validated_data)
            parent = chosen.pop("commune", None) or chosen.pop("parent", None)
            rows = referential_selectors.items(resource.kind, parent=parent, **chosen)
            return Response({"results": [_data(resource, row) for row in rows]})

        @extend_schema(
            operation_id=f"backoffice_{resource.plural}_create",
            tags=[TAG],
            summary=f"Créer : {resource.label}",
            description="L'élément naît actif.",
            request=resource.create,
            responses={
                201: resource.item,
                400: _INVALID,
                409: error_response("Code déjà utilisé (`code_taken`)."),
                **DENIED,
            },
        )
        def post(self, request: Request) -> Response:
            body = resource.create(data=request.data)
            body.is_valid(raise_exception=True)
            write = referential_services.create(
                actor_of(request), resource.kind, **body.validated_data
            )
            return Response(_data(resource, write.item), status=status.HTTP_201_CREATED)

    return ListView


def _item_view(resource: Resource) -> type[APIView]:
    class ItemView(AdminView):
        @extend_schema(
            operation_id=f"backoffice_{resource.plural}_read",
            tags=[TAG],
            summary=f"Lire : {resource.label}",
            responses={200: resource.item, 404: _NOT_FOUND, **DENIED},
        )
        def get(self, request: Request, code: str) -> Response:
            return Response(_data(resource, referential_selectors.item(resource.kind, code)))

        @extend_schema(
            operation_id=f"backoffice_{resource.plural}_update",
            tags=[TAG],
            summary=f"Modifier : {resource.label}",
            description="Champs fournis seulement. `code` et `is_active` ne se modifient pas ici.",
            request=resource.update,
            responses={200: resource.item, 400: _INVALID, 404: _NOT_FOUND, **DENIED},
        )
        def patch(self, request: Request, code: str) -> Response:
            body = resource.update(data=request.data, partial=True)
            body.is_valid(raise_exception=True)
            write = referential_services.update(
                actor_of(request), resource.kind, code, **body.validated_data
            )
            return Response(_data(resource, write.item))

        @extend_schema(
            operation_id=f"backoffice_{resource.plural}_delete",
            tags=[TAG],
            summary=f"Supprimer : {resource.label}",
            description=(
                "Seulement un élément que rien n'utilise. Sinon 409, avec `details.usage` : "
                "nombre par usage (`quartiers`, `subcategories`, `shops`, `listings`, `tariffs`, "
                "`payment_orders`), lignes supprimées ou fermées comprises. Désactiver alors."
            ),
            responses={
                204: None,
                404: _NOT_FOUND,
                409: error_response("Élément utilisé (`referential_in_use`)."),
                **DENIED,
            },
        )
        def delete(self, request: Request, code: str) -> Response:
            referential_services.delete(actor_of(request), resource.kind, code)
            return Response(status=status.HTTP_204_NO_CONTENT)

    return ItemView


def _state_view(resource: Resource, active: bool) -> type[APIView]:
    verb = "reactivate" if active else "deactivate"
    description = (
        "Rejouable. Un élément désactivé sort des listes publiques et des nouveaux choix ; ce "
        "qui l'utilise déjà le garde."
    )
    refusals: dict[int, Any] = {}
    if resource.kind == "commune" and not active:
        description += (
            " Refusé (409, sans écriture ni trace) tant qu'un boost y est en cours, en pause, "
            "payé en attente ou en cours de paiement : `details.boosts` en donne le nombre."
        )
        refusals[409] = error_response("Boosts en cours ou à venir (`commune_has_boosts`).")

    class StateView(AdminView):
        @extend_schema(
            operation_id=f"backoffice_{resource.plural}_{verb}",
            tags=[TAG],
            summary=f"{'Réactiver' if active else 'Désactiver'} : {resource.label}",
            description=description,
            request=None,
            responses={200: resource.item, 404: _NOT_FOUND, **refusals, **DENIED},
        )
        def post(self, request: Request, code: str) -> Response:
            write = referential_services.set_active(actor_of(request), resource.kind, code, active)
            return Response(_data(resource, write.item))

    return StateView


class ChangePagination(DefaultCursorPagination):
    schema_example_url = "http://api.example.org/api/v1/backoffice/referentials/changes/"


class ReferentialChangesView(AdminView):
    pagination_class = ChangePagination

    @extend_schema(
        operation_id="backoffice_referential_changes_list",
        tags=[TAG],
        summary="Trace des référentiels",
        description=(
            "La plus récente d'abord : auteur, date, état avant et après. Ni modifiable ni "
            "supprimable."
        ),
        parameters=[serializers.ReferentialChangeFilterSerializer],
        filters=False,
        responses={
            200: serializers.ReferentialChangeSerializer(many=True),
            400: error_response("Filtre invalide (`validation_error`)."),
            **DENIED,
        },
    )
    def get(self, request: Request) -> Response:
        query = serializers.ReferentialChangeFilterSerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        paginator = self.pagination_class()
        rows = referential_services.changes(**query.validated_data)
        page = paginator.paginate_queryset(rows, request, view=self)
        return paginator.get_paginated_response(
            serializers.ReferentialChangeSerializer(page, many=True).data
        )


VIEWS = {
    resource.plural: {
        "list": _list_view(resource),
        "item": _item_view(resource),
        "deactivate": _state_view(resource, False),
        "reactivate": _state_view(resource, True),
    }
    for resource in RESOURCES
}
