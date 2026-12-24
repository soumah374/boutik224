"""Hooks drf-spectacular : composant d'erreur commun et réponses d'erreur d'authentification."""

from __future__ import annotations

from typing import Any

ERROR_REF = "#/components/schemas/ErrorResponse"

ERROR_RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "description": (
        "Format d'erreur unique de l'API, produit par `apps.core.exceptions.api_exception_handler`."
    ),
    "properties": {
        "code": {
            "type": "string",
            "description": "Code machine stable (ex. `validation_error`, `not_authenticated`).",
            "example": "validation_error",
        },
        "message": {
            "type": "string",
            "description": "Message lisible, en français.",
            "example": "Données invalides.",
        },
        "details": {
            "type": "object",
            "additionalProperties": True,
            "description": "Détails structurés (ex. erreurs par champ). Vide si non applicable.",
        },
    },
    "required": ["code", "message", "details"],
}

_UNAUTHORIZED_DESCRIPTION = (
    "Authentification requise. `not_authenticated` : en-tête `Authorization: Bearer` absent. "
    "`invalid_token` : access refusé, quelle qu'en soit la cause (expiré, révoqué, forgé, "
    "appareil déconnecté) ; le message est identique et ne révèle pas la cause. "
    "Dans les deux cas, tenter `POST /auth/refresh/` une fois puis rejouer la requête."
)

_UNAUTHORIZED_EXAMPLES: dict[str, Any] = {
    "not_authenticated": {
        "summary": "En-tête Authorization absent",
        "value": {
            "code": "not_authenticated",
            "message": "Informations d'authentification non fournies.",
            "details": {},
        },
    },
    "invalid_token": {
        "summary": "Access expiré, révoqué ou forgé",
        "value": {
            "code": "invalid_token",
            "message": "Session invalide ou expirée. Reconnectez-vous.",
            "details": {},
        },
    },
}

# Début d'une description de 401 propre à un endpoint, ajoutée à la description commune.
EXTRA_401_PREFIX = "Aussi : "

_AUTH_ERRORS = {
    "401": _UNAUTHORIZED_DESCRIPTION,
    "403": "Accès refusé.",
}


_RATE_LIMIT_ERROR = (
    "Limite de débit dépassée (`rate_limited`) ; attendre le nombre de secondes de `Retry-After`."
)


def _error_response(description: str) -> dict[str, Any]:
    return {
        "description": description,
        "content": {"application/json": {"schema": {"$ref": ERROR_REF}}},
    }


def _document_unauthorized(response: dict[str, Any]) -> None:
    """Ajoute les deux codes 401 (exemples) à toute opération protégée, description précisée."""
    own = response.get("description", "")
    extra = f" {own}" if own.startswith(EXTRA_401_PREFIX) else ""
    response["description"] = _UNAUTHORIZED_DESCRIPTION + extra
    media = response.setdefault("content", {}).setdefault("application/json", {})
    media.setdefault("schema", {"$ref": ERROR_REF})
    media["examples"] = {**media.get("examples", {}), **_UNAUTHORIZED_EXAMPLES}


def _is_public(operation: dict[str, Any]) -> bool:
    return {} in operation.get("security", [])


def add_error_responses(
    result: dict[str, Any], generator: Any, request: Any, public: bool
) -> dict[str, Any]:
    """Déclare `ErrorResponse` et le référence en 401/403 (opérations protégées) et 429 (toutes)."""
    components = result.setdefault("components", {}).setdefault("schemas", {})
    components["ErrorResponse"] = ERROR_RESPONSE_SCHEMA

    for path_item in result.get("paths", {}).values():
        for operation in path_item.values():
            if not isinstance(operation, dict):
                continue
            responses = operation.setdefault("responses", {})
            responses.setdefault("429", _error_response(_RATE_LIMIT_ERROR))
            if _is_public(operation):
                continue
            for status_code, description in _AUTH_ERRORS.items():
                responses.setdefault(status_code, _error_response(description))
            _document_unauthorized(responses["401"])
    return result
