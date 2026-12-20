"""Middleware d'identifiant de requête et de journal d'accès."""

from __future__ import annotations

import logging
import re
import time
import uuid
from collections.abc import Callable

from django.http import HttpRequest, HttpResponse

from .request_context import reset_request_id, set_request_id

REQUEST_ID_HEADER = "X-Request-ID"
# Caractères sûrs, 1 à 64 : évite l'injection dans les logs et les en-têtes.
_VALID_REQUEST_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")
_SILENT_PREFIXES = ("/health/", "/metrics")

access_logger = logging.getLogger("boutik224.access")


def _incoming_or_new_id(request: HttpRequest) -> str:
    incoming = request.META.get("HTTP_X_REQUEST_ID", "")
    if _VALID_REQUEST_ID.fullmatch(incoming):
        return incoming
    return uuid.uuid4().hex


class RequestIdMiddleware:
    """Lit/génère `X-Request-ID`, le renvoie, l'injecte dans les logs, journalise l'accès."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        request_id = _incoming_or_new_id(request)
        request.request_id = request_id  # type: ignore[attr-defined]
        token = set_request_id(request_id)
        started = time.monotonic()
        try:
            response = self.get_response(request)
            response[REQUEST_ID_HEADER] = request_id
            if not request.path.startswith(_SILENT_PREFIXES):
                access_logger.info(
                    "requête traitée",
                    extra={
                        "method": request.method,
                        "path": request.path,
                        "status": response.status_code,
                        "duration_ms": round((time.monotonic() - started) * 1000, 1),
                    },
                )
            return response
        finally:
            reset_request_id(token)
