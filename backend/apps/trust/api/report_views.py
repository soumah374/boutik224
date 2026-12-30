"""Signalements (BE-035)."""

from drf_spectacular.utils import OpenApiExample, extend_schema
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.api.fields import PlainTextField, StrictIntegerField

from .. import report_services
from ..models import Report
from .schema import _error
from .views import _user


class ReportWriteSerializer(serializers.Serializer):
    target = serializers.ChoiceField(choices=Report.Target.choices)
    target_id = StrictIntegerField(min_value=1)
    reason = serializers.ChoiceField(choices=Report.Reason.choices)
    details = PlainTextField(
        max_length=report_services.DETAILS_MAX_LENGTH,
        allow_blank=True,
        default="",
        help_text="Explication facultative, lue par la modération seule.",
    )


class ReportSerializer(serializers.ModelSerializer):
    class Meta:
        model = Report
        fields = ["id", "target", "target_id", "reason", "created_at"]
        read_only_fields = fields


class ReportCreateView(APIView):
    @extend_schema(
        operation_id="reports_create",
        tags=["Signalements"],
        summary="Signaler un avis, une annonce ou une vitrine",
        description=(
            "Une seule fois par personne et par contenu. Le contenu reste visible jusqu'à la "
            "décision de l'équipe. L'auteur du signalement n'est jamais révélé. Quota par jour."
        ),
        request=ReportWriteSerializer,
        responses={
            201: ReportSerializer,
            400: _error("Cible, motif ou texte invalide (`validation_error`)."),
            401: _error("Non authentifié."),
            403: _error("Votre propre contenu (`own_content`), ou `account_unavailable`."),
            404: _error("Contenu inconnu ou non public."),
            409: _error("Déjà signalé par vous (`already_reported`)."),
            429: _error("Trop de signalements aujourd'hui (`rate_limited`)."),
        },
        examples=[
            OpenApiExample(
                "Avis injurieux",
                value={"target": "review", "target_id": 12, "reason": "offensive"},
                request_only=True,
            )
        ],
    )
    def post(self, request: Request) -> Response:
        body = ReportWriteSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        created = report_services.report(_user(request), **body.validated_data)
        return Response(ReportSerializer(created).data, status=status.HTTP_201_CREATED)
