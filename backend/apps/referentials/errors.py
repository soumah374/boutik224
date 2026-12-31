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


class ReferenceInUseError(DomainError):
    code = "referential_in_use"
    message = "Cet élément est utilisé : désactivez-le au lieu de le supprimer."
    status_code = 409

    def __init__(self, usage: dict[str, int]) -> None:
        super().__init__(details={"usage": usage})
