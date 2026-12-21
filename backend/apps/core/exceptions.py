"""Exceptions métier et gestionnaire d'erreurs DRF au format unique.

Format : {"code": "...", "message": "...", "details": {...}}
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404
from rest_framework import exceptions as drf_exceptions
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler


class DomainError(Exception):
    """Base des erreurs métier. Les sous-classes fixent code, message et status_code."""

    code: str = "domain_error"
    message: str = "Opération refusée."
    status_code: int = 400
    headers: dict[str, str] = {}  # noqa: RUF012 - jamais modifié, remplacé par instance si besoin

    def __init__(self, message: str | None = None, *, details: dict[str, Any] | None = None):
        self.message = message or type(self).message
        self.details: dict[str, Any] = details or {}
        super().__init__(self.message)


def error_payload(code: str, message: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"code": code, "message": message, "details": details or {}}


def _validation_details(detail: Any) -> dict[str, Any]:
    if isinstance(detail, dict):
        return dict(detail)
    return {"non_field_errors": detail}


def api_exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    if isinstance(exc, DomainError):
        return Response(
            error_payload(exc.code, exc.message, exc.details),
            status=exc.status_code,
            headers=exc.headers or None,
        )

    # Normalise les exceptions Django avant de déléguer à DRF.
    if isinstance(exc, Http404):
        exc = drf_exceptions.NotFound()
    elif isinstance(exc, DjangoPermissionDenied):
        exc = drf_exceptions.PermissionDenied()

    response = drf_exception_handler(exc, context)
    if response is None:
        return None

    if isinstance(exc, drf_exceptions.ValidationError):
        payload = error_payload(
            "validation_error", "Données invalides.", _validation_details(exc.detail)
        )
    elif isinstance(exc, drf_exceptions.APIException):
        payload = error_payload(str(exc.get_codes()), str(exc.detail))
    else:  # pragma: no cover - DRF ne renvoie de réponse que pour APIException
        payload = error_payload("error", "Erreur.")
    response.data = payload
    return response


class RateLimitedError(DomainError):
    """Quota dépassé : 429, code `rate_limited`, en-tête `Retry-After` (secondes)."""

    code = "rate_limited"
    message = "Trop de demandes. Réessayez plus tard."
    status_code = 429

    def __init__(self, retry_after: int):
        super().__init__(details={"retry_after": retry_after})
        self.retry_after = retry_after
        self.headers = {"Retry-After": str(retry_after)}
