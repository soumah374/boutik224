"""Paramétrage des tarifs et des durées (BE-065). Administrateurs seulement."""

from typing import Any

from django.utils import timezone
from drf_spectacular.utils import OpenApiExample, extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from apps.core import parameters
from apps.core.pagination import DefaultCursorPagination
from apps.payments import selectors as payment_selectors

from .. import settings_services
from ..errors import ContentNotFoundError
from . import settings_serializers as serializers
from .admin_base import DENIED, AdminView, actor_of, error_response

TAG = "Paramétrage"
_BASE = "http://api.example.org/api/v1/backoffice/settings/"


def _tariff(tariff_id: int) -> Any:
    return serializers.TariffSerializer(
        payment_selectors.tariffs_with_state().get(pk=tariff_id)
    ).data


class TariffPagination(DefaultCursorPagination):
    schema_example_url = f"{_BASE}tariffs/"


class ChangePagination(DefaultCursorPagination):
    schema_example_url = f"{_BASE}changes/"


class TariffsView(AdminView):
    pagination_class = TariffPagination

    @extend_schema(
        operation_id="settings_tariffs_list",
        tags=[TAG],
        summary="Tarifs en vigueur, à venir, passés et retirés",
        description="Le plus récemment saisi d'abord ; `state` filtre.",
        parameters=[serializers.TariffFilterSerializer],
        filters=False,
        responses={
            200: serializers.TariffSerializer(many=True),
            400: error_response("Filtre invalide (`validation_error`)."),
            **DENIED,
        },
    )
    def get(self, request: Request) -> Response:
        query = serializers.TariffFilterSerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        paginator = self.pagination_class()
        rows = payment_selectors.tariffs_with_state(**query.validated_data)
        page = paginator.paginate_queryset(rows, request, view=self)
        return paginator.get_paginated_response(serializers.TariffSerializer(page, many=True).data)

    @extend_schema(
        operation_id="settings_tariffs_create",
        tags=[TAG],
        summary="Saisir un tarif",
        description=(
            "S'applique aux commandes créées à partir de sa date d'effet ; les commandes "
            "existantes gardent leur montant. Le même prix déjà en vigueur, ou déjà prévu au même "
            "instant, répond 200 sans rien écrire."
        ),
        request=serializers.TariffWriteSerializer,
        responses={
            200: serializers.TariffSerializer,
            201: serializers.TariffSerializer,
            400: error_response(
                "Montant, durée, commune, date ou motif invalide (`validation_error`)."
            ),
            409: error_response("Autre tarif de cette offre au même instant (`tariff_conflict`)."),
            **DENIED,
        },
        examples=[
            OpenApiExample(
                "Requête (montant fictif)",
                value={
                    "duration_days": 7,
                    "commune": None,
                    "amount": 1,
                    "effective_from": "2027-02-01T00:00:00Z",
                    "reason": "Grille validée.",
                },
                request_only=True,
            )
        ],
    )
    def post(self, request: Request) -> Response:
        body = serializers.TariffWriteSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        written = settings_services.create_tariff(actor_of(request), **body.validated_data)
        return Response(
            _tariff(written.tariff.pk),
            status=status.HTTP_201_CREATED if written.created else status.HTTP_200_OK,
        )


class TariffWithdrawView(AdminView):
    @extend_schema(
        operation_id="settings_tariffs_withdraw",
        tags=[TAG],
        summary="Retirer un tarif",
        description=(
            "Définitif, la ligne reste. Tarif à venir : annulé. Tarif en vigueur : l'offre "
            "s'arrête (aucun prix précédent ne revient ; une commune retombe sur le tarif "
            "général). Rejouable. Les commandes existantes ne changent pas."
        ),
        request=serializers.TariffWithdrawSerializer,
        responses={
            200: serializers.TariffSerializer,
            400: error_response("Motif invalide (`validation_error`)."),
            404: error_response("Tarif inconnu."),
            409: error_response("Tarif déjà remplacé (`tariff_not_withdrawable`)."),
            **DENIED,
        },
    )
    def post(self, request: Request, tariff_id: int) -> Response:
        body = serializers.TariffWithdrawSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        settings_services.withdraw_tariff(actor_of(request), tariff_id, **body.validated_data)
        return Response(_tariff(tariff_id))


def _durations(keys: list[str]) -> list[dict[str, Any]]:
    now = timezone.now()
    return [
        {
            "key": key,
            "label": parameters.DEFINITIONS[key].label,
            "value_days": history.at(now).days,
            "default_days": parameters.DEFINITIONS[key].default(),
            "min_days": parameters.DEFINITIONS[key].minimum,
            "max_days": parameters.DEFINITIONS[key].maximum,
        }
        for key, history in zip(keys, parameters.schedules(*keys), strict=True)
    ]


class DurationsView(AdminView):
    @extend_schema(
        operation_id="settings_durations_list",
        tags=[TAG],
        summary="Durées métier réglables, avec leurs bornes",
        responses={200: serializers.DurationListSerializer, **DENIED},
    )
    def get(self, request: Request) -> Response:
        rows = _durations(list(parameters.DEFINITIONS))
        return Response(serializers.DurationListSerializer({"results": rows}).data)


class DurationView(AdminView):
    @extend_schema(
        operation_id="settings_durations_update",
        tags=[TAG],
        summary="Changer une durée",
        description=(
            "Vaut pour la suite seulement : chaque droit garde la durée en vigueur quand il est né "
            "(annonce : dernière mise à jour ; archivage : expiration ; récompense : déblocage ; "
            "carte : chaque passage ; contestation et avis : confirmation ; boost : paiement). "
            "La première saisie est enregistrée même égale au défaut, et le fige ; redemander la "
            "valeur déjà saisie n'écrit rien."
        ),
        request=serializers.DurationWriteSerializer,
        responses={
            200: serializers.DurationSerializer,
            400: error_response("Valeur hors bornes ou motif invalide (`validation_error`)."),
            404: error_response("Durée inconnue."),
            **DENIED,
        },
        examples=[
            OpenApiExample(
                "Requête",
                value={"value_days": 45, "reason": "Décision du responsable."},
                request_only=True,
            )
        ],
    )
    def put(self, request: Request, key: str) -> Response:
        if key not in parameters.DEFINITIONS:
            raise ContentNotFoundError()
        body = serializers.DurationWriteSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        data = body.validated_data
        settings_services.set_duration(
            actor_of(request), key, data["value_days"], reason=data["reason"]
        )
        return Response(serializers.DurationSerializer(_durations([key])[0]).data)


class SettingChangesView(AdminView):
    pagination_class = ChangePagination

    @extend_schema(
        operation_id="settings_changes_list",
        tags=[TAG],
        summary="Trace du paramétrage",
        description=(
            "La plus récente d'abord : auteur, date, ancienne et nouvelle valeur (GNF ou jours), "
            "motif. Ni modifiable ni supprimable."
        ),
        parameters=[serializers.SettingChangeFilterSerializer],
        filters=False,
        responses={
            200: serializers.SettingChangeSerializer(many=True),
            400: error_response("Filtre invalide (`validation_error`)."),
            **DENIED,
        },
    )
    def get(self, request: Request) -> Response:
        query = serializers.SettingChangeFilterSerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        paginator = self.pagination_class()
        rows = settings_services.changes(**query.validated_data)
        page = paginator.paginate_queryset(rows, request, view=self)
        return paginator.get_paginated_response(
            serializers.SettingChangeSerializer(page, many=True).data
        )
