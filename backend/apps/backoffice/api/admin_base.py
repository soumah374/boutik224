"""Base commune des vues réservées aux administrateurs (paramétrage, référentiels)."""

from typing import Any, cast

from drf_spectacular.utils import OpenApiResponse
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.request import Request
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.core.api.schema_hooks import ERROR_REF

from .. import settings_services


def error_response(description: str) -> OpenApiResponse:
    return OpenApiResponse(description=description, response={"$ref": ERROR_REF})


DENIED: dict[int, Any] = {
    401: error_response("Non authentifié."),
    403: error_response("Réservé aux administrateurs."),
}


class IsAdministrator(BasePermission):
    def has_permission(self, request: Request, view: APIView) -> bool:
        return settings_services.is_administrator(cast(User, request.user))


class AdminView(APIView):
    permission_classes = [IsAuthenticated, IsAdministrator]


def actor_of(request: Request) -> User:
    return cast(User, request.user)
