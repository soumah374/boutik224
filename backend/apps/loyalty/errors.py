"""Erreurs métier de la fidélité."""

from typing import Any

from apps.core.exceptions import DomainError


class ShopNotFoundError(DomainError):
    """Vitrine inconnue ou non visible : les deux cas répondent de la même façon."""

    code = "not_found"
    message = "Ressource introuvable."
    status_code = 404


class NotShopOwnerError(DomainError):
    code = "not_owner"
    message = "Vous n'êtes pas le propriétaire de cette vitrine."
    status_code = 403


class AccountUnavailableError(DomainError):
    code = "account_unavailable"
    message = "Ce compte n'est plus disponible."
    status_code = 403


class ShopClosedError(DomainError):
    code = "shop_closed"
    message = "Une vitrine fermée n'a plus de programme de fidélité."
    status_code = 409


class ProgramExistsError(DomainError):
    code = "loyalty_program_exists"
    message = "Un programme de fidélité est déjà actif pour cette vitrine."
    status_code = 409


class RewardNotFoundError(DomainError):
    code = "not_found"
    message = "Ressource introuvable."
    status_code = 404


class RewardUnavailableError(DomainError):
    code = "reward_unavailable"
    message = "Cette récompense a déjà été utilisée, a expiré ou a été annulée."
    status_code = 409


class NoActiveProgramError(DomainError):
    code = "no_loyalty_program"
    message = "Aucun programme de fidélité actif."
    status_code = 404


class InvalidTermsError(DomainError):
    """Conditions refusées : même forme qu'une erreur de validation (`details` par champ)."""

    code = "validation_error"
    message = "Données invalides."

    def __init__(self, field: str, reason: str):
        details: dict[str, Any] = {field: [reason]}
        super().__init__(details=details)


class InvalidProgramTransitionError(DomainError):
    code = "invalid_transition"
    message = "Ce changement d'état n'est pas autorisé."
    status_code = 409


class ProgramNotProfessionalError(DomainError):
    code = "not_professional"
    message = "Seul un compte professionnel peut créer ou modifier un programme de fidélité."
    status_code = 403
