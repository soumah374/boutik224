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
