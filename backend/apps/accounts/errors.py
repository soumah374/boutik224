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


class InvalidTokenError(DomainError):
    """Jeton de rafraîchissement refusé : TOUJOURS la même réponse, quelle que soit la cause.

    Forgé, expiré, mal typé, appareil inconnu ou révoqué, compte inactif, jeton déjà consommé
    (réutilisation) : aucune indication ne doit aider un attaquant à distinguer ces cas.
    """

    code = "invalid_token"
    message = "Session invalide ou expirée. Reconnectez-vous."
    status_code = 401


class DeviceNotFoundError(DomainError):
    """Appareil inexistant OU appartenant à un autre utilisateur : même réponse (pas de fuite)."""

    code = "not_found"
    message = "Appareil introuvable."
    status_code = 404


class AdminOtpBusyError(DomainError):
    """Un autre membre vient de générer un code pour ce numéro : on ne l'écrase pas."""

    code = "admin_otp_busy"
    status_code = 409

    def __init__(self, retry_after: int):
        super().__init__(
            "Un autre membre vient de générer un code pour ce numéro. "
            f"Concertez-vous, ou réessayez dans {retry_after} s."
        )
        self.retry_after = retry_after


class AdminOtpRefusedError(DomainError):
    """Génération depuis le back-office refusée (compte du personnel ou désactivé).

    Message unique : il ne dit pas lequel des deux ; la trace, elle, le précise.
    """

    code = "admin_otp_refused"
    message = "Génération impossible pour ce numéro : compte du personnel ou compte désactivé."
    status_code = 403
