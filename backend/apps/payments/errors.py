"""Erreurs métier des paiements (format d'erreur unique de l'API)."""

from apps.core.exceptions import DomainError


class InvalidOrderTransitionError(DomainError):
    code = "invalid_transition"
    message = "Ce changement d'état n'est pas autorisé."
    status_code = 409
