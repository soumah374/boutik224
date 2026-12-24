"""Erreurs métier de la vitrine (format d'erreur unique de l'API)."""

from apps.core.exceptions import DomainError


class NotProfessionalError(DomainError):
    code = "not_professional"
    message = "Seul un compte professionnel peut créer une vitrine."
    status_code = 403


class NotShopOwnerError(DomainError):
    code = "not_owner"
    message = "Vous n'êtes pas le propriétaire de cette vitrine."
    status_code = 403


class ShopAlreadyExistsError(DomainError):
    code = "shop_exists"
    message = "Ce compte possède déjà une vitrine."
    status_code = 409


class InvalidShopTransitionError(DomainError):
    code = "invalid_transition"
    message = "Ce changement d'état n'est pas autorisé."
    status_code = 409


class ShopIncompleteError(DomainError):
    """Vitrine incomplète : `details.missing` liste les éléments manquants."""

    code = "shop_incomplete"
    message = "La vitrine est incomplète."
    status_code = 422

    def __init__(self, missing: list[str]) -> None:
        super().__init__(details={"missing": missing})


class PhotoLimitError(DomainError):
    code = "photo_limit"
    message = "Nombre maximal de photos atteint."
    status_code = 400


class InvalidQrTokenError(DomainError):
    """Jeton de QR falsifié, révoqué ou de vitrine non active (même réponse dans tous les cas)."""

    code = "invalid_qr_token"
    message = "Ce QR code n'est pas valide."
    status_code = 400


class ShortCodeUnavailableError(DomainError):
    """Aucun code court libre après plusieurs tirages (collisions répétées, quasi impossible)."""

    code = "short_code_unavailable"
    message = "Création momentanément impossible, réessayez."
    status_code = 503


class ShopHiddenError(DomainError):
    """Vitrine non publique visée par un tiers : même réponse qu'une vitrine inconnue."""

    code = "not_found"
    message = "Non trouvé."  # texte exact de la 404 de DRF : réponses indiscernables
    status_code = 404


class RealizationLimitError(DomainError):
    code = "realization_limit"
    message = "La galerie est complète."
    status_code = 400


class MediaUnknownError(DomainError):
    """Média inconnu, supprimé ou appartenant à un autre compte (réponse identique)."""

    code = "media_not_found"
    message = "Média introuvable."
    status_code = 404


class MediaNotReadyError(DomainError):
    code = "media_not_ready"
    message = "L'image est encore en cours de traitement."
    status_code = 409


class MediaFailedError(DomainError):
    code = "media_failed"
    message = "Cette image a été refusée : envoyez-en une autre."
    status_code = 422


class MediaAlreadyUsedError(DomainError):
    code = "media_already_used"
    message = "Cette image est déjà dans la galerie."
    status_code = 409


class InvalidOrderError(DomainError):
    """L'ordre demandé n'est pas la liste exacte de la galerie : rien n'est modifié."""

    code = "invalid_order"
    message = "La liste doit contenir chaque réalisation de la galerie, une seule fois."
    status_code = 400


class AccountDeletedError(DomainError):
    """Écriture arrivée après la suppression du compte : la session n'est plus valable."""

    code = "account_deleted"
    message = "Ce compte a été supprimé."
    status_code = 401
