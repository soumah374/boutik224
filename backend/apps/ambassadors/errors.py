"""Erreurs métier des ambassadeurs (format d'erreur unique de l'API)."""

from apps.core.exceptions import DomainError


class AdminRequiredError(DomainError):
    code = "permission_denied"
    message = "Réservé aux administrateurs."
    status_code = 403


class AmbassadorIneligibleError(DomainError):
    code = "ambassador_ineligible"
    message = "Ce compte ne peut pas devenir ambassadeur."
    status_code = 409


class InvalidAmbassadorCodeError(DomainError):
    """Code inconnu ou désactivé : même réponse."""

    code = "invalid_ambassador_code"
    message = "Ce code ambassadeur n'est pas valide."
    status_code = 400


class NotProfessionalError(DomainError):
    code = "not_professional"
    message = "Seul un compte professionnel peut saisir un code ambassadeur."
    status_code = 403


class ShopRequiredError(DomainError):
    code = "shop_required"
    message = "Créez d'abord votre vitrine."
    status_code = 409


class AlreadyReferredError(DomainError):
    code = "already_referred"
    message = "Cette vitrine est déjà rattachée à un ambassadeur."
    status_code = 409


class ReferralTooLateError(DomainError):
    code = "referral_too_late"
    message = "Le code ambassadeur se saisit avant la première activation de la vitrine."
    status_code = 409


class SelfReferralError(DomainError):
    code = "self_referral"
    message = "Vous ne pouvez pas utiliser votre propre code."
    status_code = 409


class InvalidCommissionTransitionError(DomainError):
    code = "invalid_transition"
    message = "Ce changement d'état n'est pas autorisé."
    status_code = 409


class CommissionUnpricedError(DomainError):
    code = "commission_unpriced"
    message = "Aucun montant : saisissez un barème en vigueur."
    status_code = 409


class NotAmbassadorError(DomainError):
    code = "not_ambassador"
    message = "Réservé aux ambassadeurs."
    status_code = 403


class AmbassadorInactiveError(DomainError):
    code = "ambassador_inactive"
    message = "Votre profil d'ambassadeur est désactivé."
    status_code = 403


class VisitedShopNotFoundError(DomainError):
    code = "not_found"
    message = "Non trouvé."
    status_code = 404


class VisitedShopClosedError(DomainError):
    code = "shop_closed"
    message = "La vitrine est fermée."
    status_code = 409


class VisitedShopPlaceMissingError(DomainError):
    """Le badge atteste d'un lieu : sans quartier, il n'y a rien à vérifier."""

    code = "shop_place_required"
    message = "La vitrine n'a pas encore de quartier."
    status_code = 409


class VisitLocationRequiredError(DomainError):
    code = "visit_location_required"
    message = "Votre position est nécessaire pour enregistrer la visite."
    status_code = 400


class VisitedShopLocationMissingError(DomainError):
    """Sans position de la boutique, rien à comparer : celle de l'ambassadeur ne la remplace pas."""

    code = "shop_location_required"
    message = "Le professionnel doit d'abord enregistrer la position de sa boutique."
    status_code = 409


class VisitTooFarError(DomainError):
    """Ni la position de la boutique ni la distance ne figurent dans la réponse."""

    code = "visit_too_far"
    message = "Vous êtes trop loin de la boutique : la visite se fait sur place."
    status_code = 409


class OwnRecordError(DomainError):
    """Ambassadeur devenu membre de l'équipe (BE-067) : un autre administrateur agit."""

    code = "own_record"
    message = (
        "Vous ne pouvez pas agir sur votre propre commission, votre propre code ni le barème "
        "qui la fixe : un autre administrateur doit le faire."
    )
    status_code = 403
