"""Erreurs métier de l'authentification par OTP."""

from apps.core.exceptions import DomainError

from .email_address import INVALID_EMAIL_MESSAGE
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


# ------------------------------------------------------------- comptes internes (BE-067)
class TeamForbiddenError(DomainError):
    code = "permission_denied"
    message = "Réservé à l'équipe habilitée."
    status_code = 403


class AccountNotFoundError(DomainError):
    """Compte inconnu OU que l'auteur n'a pas le droit de voir : même réponse."""

    code = "not_found"
    message = "Compte introuvable."
    status_code = 404


class OwnAccountError(DomainError):
    code = "own_account"
    message = "Vous ne pouvez pas agir sur votre propre compte."
    status_code = 403


class SuperuserRequiredError(DomainError):
    code = "superuser_required"
    message = "Seul un superutilisateur peut agir sur un superutilisateur."
    status_code = 403


class LastAdminError(DomainError):
    code = "last_admin"
    message = "Le dernier administrateur actif ne peut être ni suspendu, ni retiré, ni supprimé."
    status_code = 409


class AccountAnonymizedError(DomainError):
    code = "account_anonymized"
    message = "Ce compte a été supprimé : il ne peut plus changer."
    status_code = 409


class AccountNotEligibleError(DomainError):
    code = "account_not_eligible"
    message = "Ce compte doit être actif et avoir un numéro vérifié."
    status_code = 409


class LegalNotPublishedError(DomainError):
    """Aucune version publiée : rien à accepter, rien n'est enregistré (BE-075)."""

    code = "legal_not_published"
    message = "Ce texte n'est pas encore publié."
    status_code = 409


class LegalVersionOutdatedError(DomainError):
    """Version inconnue ou dépassée. `details` : la version courante, par champ de la demande."""

    code = "legal_version_outdated"
    message = "Ce texte a changé. Relisez la version actuelle avant de l'accepter."
    status_code = 409

    def __init__(self, current: dict[str, str]) -> None:
        super().__init__(details=dict(current))


class LegalDocumentMissingError(DomainError):
    """Un document en attente n'est pas dans la demande (BE-075). `details` : sa version courante,
    par champ de la demande."""

    code = "legal_document_missing"
    message = "Un texte à accepter manque dans la demande."
    status_code = 409

    def __init__(self, missing: dict[str, str]) -> None:
        super().__init__(details=dict(missing))


# ------------------------------------------------------------ adresse e-mail (BE-014-a)
class InvalidEmailError(DomainError):
    code = "validation_error"
    message = "Données invalides."
    status_code = 400

    def __init__(self) -> None:
        super().__init__(details={"email": [INVALID_EMAIL_MESSAGE]})


class InvalidCodeError(DomainError):
    """Code faux, expiré, déjà utilisé, ou adresse qui ne peut pas être liée : même réponse.

    400 et non 401 : la session, elle, est valable.
    """

    code = "invalid_code"
    message = "Code invalide ou expiré."
    status_code = 400


class EmailChannelDisabledError(DomainError):
    code = "email_channel_disabled"
    message = "L'e-mail n'est pas disponible pour le moment. Utilisez le SMS."
    status_code = 409


class EmailNotSetError(DomainError):
    code = "email_not_set"
    message = "Aucune adresse e-mail vérifiée sur ce compte."
    status_code = 409


class EmailNotAllowedError(DomainError):
    code = "email_not_allowed"
    message = "Les comptes de l'équipe se connectent par SMS uniquement."
    status_code = 403


class SmsConfirmationRequiredError(DomainError):
    code = "sms_confirmation_required"
    message = "Pour changer d'adresse, demandez un code de confirmation par SMS."
    status_code = 409


class PhoneNotVerifiedError(DomainError):
    code = "phone_not_verified"
    message = "Reconnectez-vous avec un code reçu par SMS, puis réessayez."
    status_code = 409
