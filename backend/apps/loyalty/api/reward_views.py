"""Récompenses à remettre par le professionnel (BE-042)."""

from typing import Any, cast

from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_field
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.core import parameters
from apps.core.pagination import DefaultCursorPagination

from .. import reward_services
from ..models import Reward
from .schema import _HIDDEN, _NOT_OWNER, TAG, _error


class RewardSerializer(serializers.ModelSerializer):
    reward = serializers.CharField(source="version.reward", help_text="Ce qui est offert.")
    expires_at = serializers.SerializerMethodField()

    class Meta:
        model = Reward
        fields = ["id", "reward", "status", "unlocked_at", "expires_at", "used_at"]
        read_only_fields = fields

    @extend_schema_field(serializers.DateTimeField())
    def get_expires_at(self, obj: Reward) -> str:
        context = cast(dict[str, Any], self.context)
        if "validity" not in context:  # une lecture pour toute la liste
            context["validity"] = parameters.schedule(parameters.REWARD_VALIDITY)
        validity = self.context["validity"]
        return serializers.DateTimeField().to_representation(obj.expires_at(validity))


class UsableRewardSerializer(RewardSerializer):
    last_visit_at = serializers.DateTimeField(
        allow_null=True, read_only=True, help_text="Dernier passage de ce client."
    )

    class Meta(RewardSerializer.Meta):
        fields = [*RewardSerializer.Meta.fields, "last_visit_at"]
        read_only_fields = fields


class RewardFilterSerializer(serializers.Serializer):
    transaction_id = serializers.IntegerField(
        min_value=1,
        max_value=2**63 - 1,
        required=False,
        help_text="Passage confirmé : seulement les récompenses de ce client.",
    )


class RewardPagination(DefaultCursorPagination):
    schema_example_url = "http://api.example.org/api/v1/shops/7/rewards/"


class RewardListView(APIView):
    permission_classes = [IsAuthenticated]
    pagination_class = RewardPagination

    @extend_schema(
        operation_id="shops_rewards_list",
        tags=[TAG],
        summary="Récompenses à remettre",
        description=(
            "Propriétaire seul. Récompenses débloquées et encore valables. Pour servir le client "
            "présent, confirmer son passage puis filtrer par `transaction_id` (le crédit suit de "
            "quelques secondes). Aucun client n'est nommé."
        ),
        parameters=[RewardFilterSerializer],
        filters=False,
        responses={
            200: UsableRewardSerializer(many=True),
            400: _error("Filtre invalide (`validation_error`)."),
            403: _NOT_OWNER,
            404: _error(f"{_HIDDEN}."),
        },
    )
    def get(self, request: Request, shop_id: int) -> Response:
        query = RewardFilterSerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        rows = reward_services.usable_rewards(
            cast(User, request.user), shop_id, **query.validated_data
        )
        paginator = self.pagination_class()
        page = paginator.paginate_queryset(rows, request, view=self)
        return paginator.get_paginated_response(UsableRewardSerializer(page, many=True).data)


class RewardUseView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="shops_rewards_use",
        tags=[TAG],
        summary="Remettre une récompense",
        description=(
            "Propriétaire seul, une seule fois, avant `expires_at` (60 jours après le "
            "déblocage par défaut, durée réglable). Le coût de la récompense est "
            "retiré de la carte ; les tampons en plus restent. Le client est prévenu."
        ),
        request=None,
        responses={
            200: OpenApiResponse(RewardSerializer),
            403: _NOT_OWNER,
            404: _error(f"{_HIDDEN}, ou récompense inconnue dans cette vitrine."),
            409: _error("Déjà utilisée, expirée ou annulée (`reward_unavailable`)."),
        },
    )
    def post(self, request: Request, shop_id: int, reward_id: int) -> Response:
        reward = reward_services.use_reward(cast(User, request.user), shop_id, reward_id)
        return Response(RewardSerializer(reward).data)
