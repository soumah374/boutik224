"""Erreurs métier des transactions. Aucune ne reprend le jeton scanné."""

from apps.core.exceptions import DomainError


class DailyTransactionExistsError(DomainError):
    code = "daily_transaction_exists"
    message = "Une prestation est déjà enregistrée aujourd'hui dans cette boutique."
    status_code = 409


class OwnShopError(DomainError):
    code = "own_shop"
    message = "Vous ne pouvez pas confirmer une prestation dans votre propre boutique."
    status_code = 403


class AccountUnavailableError(DomainError):
    code = "account_unavailable"
    message = "Ce compte ne peut pas confirmer de prestation."
    status_code = 403


class NotShopOwnerError(DomainError):
    code = "not_owner"
    message = "Vous n'êtes pas le propriétaire de cette vitrine."
    status_code = 403


class InvalidTransactionTransitionError(DomainError):
    code = "invalid_transition"
    message = "Ce changement d'état n'est pas autorisé."
    status_code = 409
