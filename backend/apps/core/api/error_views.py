"""Gestionnaires d'erreurs HTTP Django (404, 500, 400) : JSON commun sous `/api/`.

Hors `/api/` (admin, sondes, pages publiques) le comportement Django par défaut est conservé.
Le 500 ne contient aucun détail : la trace est déjà journalisée par `django.request`.
"""

from __future__ import annotations

from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views import defaults

from apps.core.exceptions import error_payload

API_PREFIX = "/api/"


def _is_api(request: HttpRequest) -> bool:
    return request.path.startswith(API_PREFIX)


def _json(status: int, code: str, message: str) -> JsonResponse:
    return JsonResponse(error_payload(code, message), status=status)


def not_found(request: HttpRequest, exception: Exception | None = None) -> HttpResponse:
    if _is_api(request):
        return _json(404, "not_found", "Ressource introuvable.")
    return defaults.page_not_found(request, exception)


def server_error(request: HttpRequest) -> HttpResponse:
    if _is_api(request):
        return _json(500, "server_error", "Erreur interne du serveur.")
    return defaults.server_error(request)


def bad_request(request: HttpRequest, exception: Exception | None = None) -> HttpResponse:
    if _is_api(request):
        return _json(400, "bad_request", "Requête invalide.")
    return defaults.bad_request(request, exception)  # type: ignore[arg-type]
