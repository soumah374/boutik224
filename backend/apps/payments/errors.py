"""Erreurs métier des paiements (format d'erreur unique de l'API)."""

from apps.core.exceptions import DomainError


class InvalidOrderTransitionError(DomainError):
    code = "invalid_transition"
    message = "Ce changement d'état n'est pas autorisé."
    status_code = 409


class PriceUnavailableError(DomainError):
    code = "price_unavailable"
    message = "Aucun tarif n'est disponible pour cette offre."
    status_code = 409


class IdempotencyConflictError(DomainError):
    code = "idempotency_conflict"
    message = "Cette clé d'idempotence a déjà servi pour une autre demande."
    status_code = 409


class InvalidOrderError(DomainError):
    """Règle entre champs : même forme qu'une erreur de validation (`details` par champ)."""

    code = "validation_error"
    message = "Données invalides."
    status_code = 400


class OrderAccountDeletedError(DomainError):
    """Compte supprimé pendant la requête (même réponse que pour la vitrine)."""

    code = "account_deleted"
    message = "Ce compte a été supprimé."
    status_code = 401
