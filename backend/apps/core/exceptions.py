"""Exceptions métier et gestionnaire d'erreurs DRF au format unique.

Format : {"code": "...", "message": "...", "details": {...}}
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Any

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404
from rest_framework import exceptions as drf_exceptions
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

RATE_LIMITED_CODE = "rate_limited"
RATE_LIMITED_MESSAGE = "Trop de demandes. Réessayez plus tard."
PARSE_ERROR_MESSAGE = "Corps de requête illisible."


class DomainError(Exception):
    """Base des erreurs métier. Les sous-classes fixent code, message et status_code."""

    code: str = "domain_error"
    message: str = "Opération refusée."
    status_code: int = 400
    headers: Mapping[str, str] = MappingProxyType({})  # en lecture seule : jamais partagé

    def __init__(self, message: str | None = None, *, details: dict[str, Any] | None = None):
        self.message = message or type(self).message
        self.details: dict[str, Any] = details or {}
        super().__init__(self.message)


def error_payload(code: str, message: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"code": code, "message": message, "details": details or {}}


def _validation_details(detail: Any) -> dict[str, Any]:
    """`details` d'une 400 : dict conservé tel quel (imbrication comprise), sinon enveloppé."""
    if isinstance(detail, dict):
        return dict(detail)
    return {"non_field_errors": detail}


def _api_exception_payload(exc: drf_exceptions.APIException) -> dict[str, Any]:
    """Code, message (texte) et details (structure) d'une APIException non validation."""
    if isinstance(exc, drf_exceptions.Throttled):
        wait = getattr(exc, "wait", None)
        details: dict[str, Any] = {"retry_after": int(wait)} if wait else {}
        return error_payload(RATE_LIMITED_CODE, RATE_LIMITED_MESSAGE, details)
    if isinstance(exc, drf_exceptions.ParseError):
        # Le texte natif du parseur (anglais, détaille le JSON reçu) n'est pas exposé.
        return error_payload("parse_error", PARSE_ERROR_MESSAGE)
    if isinstance(exc.detail, dict | list):
        # Détail structuré : va dans `details`, le message reste un texte lisible.
        structured: Any = exc.detail
        details = structured if isinstance(structured, dict) else {"non_field_errors": structured}
        return error_payload("error", str(exc.default_detail), dict(details))
    return error_payload(str(exc.get_codes()), str(exc.detail))


def api_exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    if isinstance(exc, DomainError):
        return Response(
            error_payload(exc.code, exc.message, exc.details),
            status=exc.status_code,
            headers=dict(exc.headers) or None,
        )

    # Normalise les exceptions Django avant de déléguer à DRF.
    if isinstance(exc, Http404):
        exc = drf_exceptions.NotFound()
    elif isinstance(exc, DjangoPermissionDenied):
        exc = drf_exceptions.PermissionDenied()

    response = drf_exception_handler(exc, context)
    if response is None or not isinstance(exc, drf_exceptions.APIException):
        return response  # exception inattendue : laissée au gestionnaire 500 (JSON sous /api/)

    if isinstance(exc, drf_exceptions.ValidationError):
        response.data = error_payload(
            "validation_error", "Données invalides.", _validation_details(exc.detail)
        )
    else:
        response.data = _api_exception_payload(exc)
    return response


class RateLimitedError(DomainError):
    """Quota dépassé : 429, code `rate_limited`, en-tête `Retry-After` (secondes)."""

    code = RATE_LIMITED_CODE
    message = RATE_LIMITED_MESSAGE
    status_code = 429

    def __init__(self, retry_after: int):
        super().__init__(details={"retry_after": retry_after})
        self.retry_after = retry_after
        self.headers = MappingProxyType({"Retry-After": str(retry_after)})
