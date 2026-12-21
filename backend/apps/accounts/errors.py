"""Erreurs métier de l'authentification par OTP."""

from apps.core.exceptions import DomainError

from .phone import INVALID_PHONE_MESSAGE


class InvalidPhoneError(DomainError):
    """Numéro refusé : même format que les erreurs de validation DRF (champ `phone`)."""

    code = "validation_error"
    message = "Données invalides."
    status_code = 400

    def __init__(self) -> None:
        super().__init__(details={"phone": [INVALID_PHONE_MESSAGE]})


class OtpUnavailableError(DomainError):
    """Envoi impossible (fournisseur SMS ou Redis indisponible) : à réessayer."""

    code = "otp_unavailable"
    message = "Envoi du code momentanément impossible. Réessayez dans quelques instants."
    status_code = 503
