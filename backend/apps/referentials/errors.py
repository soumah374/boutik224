"""Erreurs métier des référentiels."""

from apps.core.exceptions import DomainError


class ReferenceNotFoundError(DomainError):
    code = "not_found"
    message = "Ressource introuvable."
    status_code = 404


class CodeTakenError(DomainError):
    code = "code_taken"
    message = "Ce code est déjà utilisé."
    status_code = 409


class InvalidReferenceError(DomainError):
    code = "validation_error"
    message = "Données invalides."

    def __init__(self, field: str, reason: str) -> None:
        super().__init__(details={field: [reason]})
