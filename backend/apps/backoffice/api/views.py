"""Modération (BE-063) : file, contenus, décisions, contestations. Équipe seulement."""

from typing import Any, cast

from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.core.api.schema_hooks import ERROR_REF
from apps.core.pagination import DefaultCursorPagination
from apps.trust import report_services
from apps.trust import selectors as trust_selectors

from .. import selectors, services
from ..errors import ContentNotFoundError
from . import serializers

TAG = "Modération"
RECENT = 50
_FILTER_TARGET = OpenApiParameter(
    "target", str, enum=[value for value, _ in serializers.CONTENT_TARGETS]
)


def _error(description: str) -> OpenApiResponse:
    return OpenApiResponse(description=description, response={"$ref": ERROR_REF})


_DENIED: dict[int, Any] = {401: _error("Non authentifié."), 403: _error("Réservé à l'équipe.")}


class IsModerator(BasePermission):
    def has_permission(self, request: Request, view: APIView) -> bool:
        return services.is_moderator(cast(User, request.user))


class ModerationView(APIView):
    permission_classes = [IsAuthenticated, IsModerator]


class ReportedContentPagination(DefaultCursorPagination):
    ordering = "first_report_id"
    schema_example_url = "http://api.example.org/api/v1/backoffice/moderation/reports/"


class ActionPagination(DefaultCursorPagination):
    schema_example_url = "http://api.example.org/api/v1/backoffice/moderation/actions/"


class DisputePagination(DefaultCursorPagination):
    ordering = "id"
    schema_example_url = "http://api.example.org/api/v1/backoffice/moderation/disputes/"


class ReportQueueView(ModerationView):
    pagination_class = ReportedContentPagination

    @extend_schema(
        operation_id="moderation_reports_list",
        tags=[TAG],
        summary="File des contenus signalés",
        description="Une ligne par contenu, le plus anciennement signalé d'abord.",
        parameters=[_FILTER_TARGET],
        filters=False,
        responses={
            200: serializers.ReportedContentSerializer(many=True),
            400: _error("Filtre invalide (`validation_error`)."),
            **_DENIED,
        },
    )
    def get(self, request: Request) -> Response:
        query = serializers.QueueFilterSerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        paginator = self.pagination_class()
        rows = report_services.reported_contents(query.validated_data.get("target"))
        page = paginator.paginate_queryset(rows, request, view=self) or []
        found = selectors.contents((row["target"], row["target_id"]) for row in page)
        body = serializers.ReportedContentSerializer(page, many=True, context={"contents": found})
        return paginator.get_paginated_response(body.data)


class ContentView(ModerationView):
    @extend_schema(
        operation_id="moderation_contents_retrieve",
        tags=[TAG],
        summary="Un contenu, ses signalements et les décisions déjà prises",
        description=(
            "Contenu suspendu ou masqué compris. L'auteur d'un signalement n'est jamais indiqué."
        ),
        parameters=[
            OpenApiParameter(
                "target",
                str,
                OpenApiParameter.PATH,
                enum=[value for value, _ in serializers.CONTENT_TARGETS],
            )
        ],
        responses={
            200: serializers.ModeratedContentSerializer,
            **_DENIED,
            404: _error("Contenu inconnu, supprimé ou jamais publié."),
        },
    )
    def get(self, request: Request, target: str, target_id: int) -> Response:
        content = selectors.contents([(target, target_id)]).get((target, target_id))
        if content is None:
            raise ContentNotFoundError()
        body = {
            "content": content,
            "reports": report_services.reports_on(target, target_id)[:RECENT],
            "actions": selectors.actions(target, target_id).order_by("-pk")[:RECENT],
        }
        return Response(serializers.ModeratedContentSerializer(body).data)


class ActionsView(ModerationView):
    pagination_class = ActionPagination

    @extend_schema(
        operation_id="moderation_actions_list",
        tags=[TAG],
        summary="Trace des décisions",
        description="La plus récente d'abord. Une décision n'est ni modifiable ni supprimable.",
        parameters=[serializers.ActionFilterSerializer],
        filters=False,
        responses={
            200: serializers.ModerationActionSerializer(many=True),
            400: _error("Filtre invalide (`validation_error`)."),
            **_DENIED,
        },
    )
    def get(self, request: Request) -> Response:
        query = serializers.ActionFilterSerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        paginator = self.pagination_class()
        rows = selectors.actions(**query.validated_data)
        page = paginator.paginate_queryset(rows, request, view=self)
        return paginator.get_paginated_response(
            serializers.ModerationActionSerializer(page, many=True).data
        )

    @extend_schema(
        operation_id="moderation_actions_create",
        tags=[TAG],
        summary="Décider d'un avis, d'une annonce ou d'une vitrine",
        description=(
            "`hide` : avis seulement ; `suspend` : annonce ou vitrine ; `restore` annule l'un ou "
            "l'autre ; `keep` rejette les signalements ouverts. L'auteur est prévenu, sauf pour "
            "`keep`."
        ),
        request=serializers.ModerationActionWriteSerializer,
        responses={
            201: serializers.ModerationActionSerializer,
            400: _error("Action, motif ou note invalide (`validation_error`)."),
            401: _error("Non authentifié."),
            403: _error("Réservé à l'équipe, ou votre propre contenu (`own_content`)."),
            404: _error("Contenu inconnu, supprimé ou jamais publié."),
            409: _error("État incompatible, ou aucun signalement (`nothing_to_decide`)."),
        },
    )
    def post(self, request: Request) -> Response:
        body = serializers.ModerationActionWriteSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        trace = services.moderate(cast(User, request.user), **body.validated_data)
        return Response(
            serializers.ModerationActionSerializer(trace).data, status=status.HTTP_201_CREATED
        )


class DisputeQueueView(ModerationView):
    pagination_class = DisputePagination

    @extend_schema(
        operation_id="moderation_disputes_list",
        tags=[TAG],
        summary="Contestations à traiter",
        description="La plus ancienne d'abord. Le client n'est pas identifié.",
        filters=False,
        responses={200: serializers.ModerationDisputeSerializer(many=True), **_DENIED},
    )
    def get(self, request: Request) -> Response:
        paginator = self.pagination_class()
        rows = trust_selectors.open_disputes()
        page = paginator.paginate_queryset(rows, request, view=self) or []
        return paginator.get_paginated_response(serializers.dispute_representation(page))


class DisputeDecisionView(ModerationView):
    @extend_schema(
        operation_id="moderation_disputes_decide",
        tags=[TAG],
        summary="Accepter ou rejeter une contestation",
        description=(
            "Définitif. Acceptée : le passage est annulé, son avis et son crédit de fidélité sont "
            "retirés. Le client est prévenu."
        ),
        request=serializers.DisputeDecisionSerializer,
        responses={
            200: serializers.ModerationDisputeSerializer,
            400: _error("Décision ou note invalide (`validation_error`)."),
            401: _error("Non authentifié."),
            403: _error("Réservé à l'équipe, ou votre propre passage (`own_content`)."),
            404: _error("Contestation inconnue."),
            409: _error("Déjà décidée."),
        },
    )
    def post(self, request: Request, dispute_id: int) -> Response:
        body = serializers.DisputeDecisionSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        dispute = services.decide_dispute(
            cast(User, request.user), dispute_id, **body.validated_data
        )
        return Response(serializers.dispute_representation([dispute])[0])
