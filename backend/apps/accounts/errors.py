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


class VerificationUnavailableError(OtpUnavailableError):
    """Vérification impossible (Redis indisponible ou conflits répétés) : échec fermé."""

    message = "Vérification momentanément impossible. Réessayez dans quelques instants."


class InvalidOtpError(DomainError):
    """Code faux, expiré, invalidé, jamais demandé ou numéro inconnu : toujours la même réponse.

    Aucun détail (ni nombre d'essais restants, ni cause) : pas d'énumération de comptes ni d'aide
    à la force brute.
    """

    code = "invalid_otp"
    message = "Code invalide ou expiré."
    status_code = 401


class AccountDisabledError(DomainError):
    """Compte désactivé, après preuve du code (le titulaire du numéro peut le savoir)."""

    code = "account_disabled"
    message = "Ce compte est désactivé. Contactez le support."
    status_code = 403
