"""GET /backoffice/journal/ (BE-067). Administrateurs seulement."""

import base64
import binascii
from datetime import datetime
from typing import Any

from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.utils.urls import replace_query_param

from apps.core.pagination import DefaultCursorPagination

from .. import journal_selectors as journal
from .admin_base import DENIED, AdminView, error_response
from .serializers import MAX_ID


class JournalFilterSerializer(serializers.Serializer):
    source = serializers.ChoiceField(choices=journal.SOURCES, required=False)  # type: ignore[assignment]
    actor_id = serializers.IntegerField(min_value=1, max_value=MAX_ID, required=False)
    target_type = serializers.CharField(max_length=60, required=False)
    target_id = serializers.CharField(
        max_length=200, required=False, help_text="Avec `target_type`."
    )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if "target_id" in attrs and "target_type" not in attrs:
            raise serializers.ValidationError({"target_type": ["Ce champ est obligatoire."]})
        return attrs


class JournalActorSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField(help_text="Vide quand la personne a agi sur son propre compte.")


class JournalEntrySerializer(serializers.Serializer):
    id = serializers.CharField(help_text="`source:identifiant`, unique.")
    source = serializers.ChoiceField(choices=journal.SOURCES)  # type: ignore[assignment]
    created_at = serializers.DateTimeField()
    actor = JournalActorSerializer()
    action = serializers.CharField(help_text="Par exemple `account.suspended`.")
    target_type = serializers.CharField()
    target_id = serializers.CharField(allow_null=True)
    reason = serializers.CharField(help_text="Motif interne, numéros masqués ; souvent vide.")
    details = serializers.DictField()


class JournalPageSerializer(serializers.Serializer):
    next = serializers.URLField(allow_null=True)
    results = JournalEntrySerializer(many=True)


def _encode(position: journal.Position) -> str:
    raw = f"{position.at.isoformat()}|{position.rank}|{position.pk}"
    return base64.urlsafe_b64encode(raw.encode()).decode()


def _decode(cursor: str) -> journal.Position:
    try:
        at, rank, pk = base64.urlsafe_b64decode(cursor.encode()).decode().split("|")
        position = journal.Position(datetime.fromisoformat(at), int(rank), int(pk))
    except (ValueError, binascii.Error):
        raise NotFound("Curseur invalide.") from None
    if timezone.is_naive(position.at) or not 0 <= position.pk <= MAX_ID:
        raise NotFound("Curseur invalide.")
    return position


def _page_size(raw: str | None) -> int:
    """Même règle que les autres listes."""
    pagination = DefaultCursorPagination
    if raw is None or not raw.isascii() or not raw.isdigit() or len(raw) > 6 or int(raw) == 0:
        return pagination.page_size
    return min(int(raw), pagination.max_page_size)


class JournalView(AdminView):
    @extend_schema(
        operation_id="journal_list",
        tags=["Journal"],
        summary="Journal d'audit",
        description=(
            "Toutes les actions d'administration, la plus récente d'abord : modération, tarifs et "
            "durées, référentiels, comptes et rôles, ambassadeurs, remboursements, codes générés "
            "et écritures de l'admin Django, ainsi que les passages en professionnel à la "
            "création d'une vitrine (`account.became_pro`, auteur : la personne, sans son nom). "
            "Lecture seule. Les codes générés sont effacés après "
            "leur durée de conservation."
        ),
        parameters=[
            JournalFilterSerializer,
            OpenApiParameter("cursor", str, description="Valeur opaque reprise de `next`."),
            OpenApiParameter("limit", int, description="Taille de page : 20, au plus 100."),
        ],
        filters=False,
        responses={
            200: JournalPageSerializer,
            400: error_response("Filtre invalide (`validation_error`)."),
            **DENIED,
            404: error_response("Curseur invalide (`not_found`)."),
        },
    )
    def get(self, request: Request) -> Response:
        query = JournalFilterSerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        data = dict(query.validated_data)
        source = data.pop("source", None)
        after = None
        if "cursor" in request.query_params:
            after = _decode(request.query_params["cursor"])
        size = _page_size(request.query_params.get("limit"))
        found = journal.lines(journal.Filters(**data), source=source, after=after, limit=size + 1)
        next_url = None
        if len(found) > size:
            found = found[:size]
            next_url = replace_query_param(
                request.build_absolute_uri(), "cursor", _encode(found[-1].position)
            )
        names = journal.actor_names(found)
        results = [
            {
                "id": f"{line.source}:{line.position.pk}",
                "source": line.source,
                "created_at": line.position.at,
                "actor": {"id": line.actor_id, "name": journal.shown_name(line, names)},
                "action": line.action,
                "target_type": line.target_type,
                "target_id": line.target_id,
                "reason": line.reason,
                "details": line.details,
            }
            for line in found
        ]
        return Response(
            {"next": next_url, "results": JournalEntrySerializer(results, many=True).data}
        )
