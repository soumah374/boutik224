"""Fichier clients du professionnel (BE-044)."""

from typing import Any, cast

from drf_spectacular.utils import OpenApiExample, extend_schema, extend_schema_field
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.accounts.phone import mask_phone
from apps.core.log_filters import mask_free_text
from apps.core.pagination import DefaultCursorPagination

from ..customer_selectors import customers
from ..models import Card, Program
from .schema import _HIDDEN, _NOT_OWNER, TAG, _error


class CustomerSerializer(serializers.ModelSerializer):
    name = serializers.SerializerMethodField(
        help_text="Vide si le client n'a pas de compte ou n'a pas donné son nom."
    )
    phone = serializers.SerializerMethodField(
        help_text="Numéro masqué, deux derniers chiffres seulement ; nul sans compte."
    )
    last_visit_at = serializers.DateTimeField()
    goal = serializers.IntegerField(source="version.goal")
    kind = serializers.ChoiceField(source="version.program.kind", choices=Program.Kind.choices)
    has_reward = serializers.BooleanField(help_text="Une récompense est à remettre.")

    class Meta:
        model = Card
        fields = ["id", "name", "phone", "last_visit_at", "balance", "goal", "kind", "has_reward"]
        read_only_fields = fields

    def get_name(self, obj: Card) -> str:
        return "" if obj.client is None else mask_free_text(obj.client.full_name)

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_phone(self, obj: Card) -> str | None:
        return None if obj.client is None else mask_phone(obj.client.phone)


class CustomerFilterSerializer(serializers.Serializer):
    q = serializers.CharField(
        max_length=100, required=False, allow_blank=True, help_text="Partie du nom."
    )
    has_reward = serializers.BooleanField(required=False)
    not_seen_days = serializers.IntegerField(
        min_value=1, max_value=3650, required=False, help_text="Sans passage depuis tant de jours."
    )


class CustomerPagination(DefaultCursorPagination):
    schema_example_url = "http://api.example.org/api/v1/shops/7/customers/"

    def get_ordering(self, request: Request, queryset: Any, view: Any) -> tuple[str, ...]:
        return ("-last_visit_at", "-id")  # `id` départage deux passages du même instant


class CustomerListView(APIView):
    permission_classes = [IsAuthenticated]
    pagination_class = CustomerPagination

    @extend_schema(
        operation_id="shops_customers_list",
        tags=[TAG],
        summary="Mon fichier clients",
        description=(
            "Propriétaire seul : les clients qui ont une carte de fidélité dans sa vitrine, le "
            "plus récemment venu d'abord. Le numéro complet n'est jamais donné. Réponse "
            "`Cache-Control: no-store`."
        ),
        parameters=[CustomerFilterSerializer],
        filters=False,
        responses={
            200: CustomerSerializer(many=True),
            400: _error("Filtre invalide (`validation_error`)."),
            401: _error("Non authentifié."),
            403: _NOT_OWNER,
            404: _error(f"{_HIDDEN}, ou curseur invalide."),
        },
        examples=[
            OpenApiExample(
                "Client",
                value={
                    "id": 12,
                    "name": "Mariama Diallo",
                    "phone": "+224 ******56",
                    "last_visit_at": "2026-12-28T10:00:00Z",
                    "balance": 7,
                    "goal": 10,
                    "kind": "stamps",
                    "has_reward": False,
                },
                response_only=True,
                status_codes=["200"],
            )
        ],
    )
    def get(self, request: Request, shop_id: int) -> Response:
        # `dict()` : dans un formulaire, un booléen absent vaudrait « faux ».
        query = CustomerFilterSerializer(data=request.query_params.dict())
        query.is_valid(raise_exception=True)
        rows = customers(cast(User, request.user), shop_id, **query.validated_data)
        paginator = self.pagination_class()
        page = paginator.paginate_queryset(rows, request, view=self)
        response = paginator.get_paginated_response(CustomerSerializer(page, many=True).data)
        response["Cache-Control"] = "no-store"
        return response
