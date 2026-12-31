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


class ShopNotActiveError(DomainError):
    code = "shop_not_active"
    message = "Votre vitrine doit être active pour enregistrer une prestation."
    status_code = 403


class InvalidPhoneError(DomainError):
    code = "invalid_phone"
    message = "Saisissez un numéro mobile guinéen."


class SmsUnavailableError(DomainError):
    code = "sms_unavailable"
    message = "L'envoi du code est momentanément indisponible. Réessayez plus tard."
    status_code = 503


class TransactionNotFoundError(DomainError):
    code = "not_found"
    message = "Ressource introuvable."
    status_code = 404


class InvalidCodeError(DomainError):
    code = "invalid_code"
    message = "Ce code n'est pas valide."


class TransactionExpiredError(DomainError):
    code = "transaction_expired"
    message = "Cette demande a expiré. Saisissez à nouveau le numéro du client."
    status_code = 409


class NotDisputableError(DomainError):
    code = "not_disputable"
    message = "Seule une prestation confirmée peut être contestée."
    status_code = 409


class DisputeWindowClosedError(DomainError):
    code = "dispute_window_closed"
    message = "Le délai pour contester est dépassé."
    status_code = 409

    def __init__(self, days: int):
        unit = "jour" if days == 1 else "jours"
        super().__init__(f"Le délai de {days} {unit} pour contester est dépassé.")


class DisputeExistsError(DomainError):
    code = "dispute_exists"
    message = "Cette prestation est déjà contestée."
    status_code = 409


class InvalidDisputeTransitionError(DomainError):
    code = "invalid_transition"
    message = "Cette contestation est déjà tranchée."
    status_code = 409


class ModerationForbiddenError(DomainError):
    code = "permission_denied"
    message = "Décision réservée à la modération."
    status_code = 403


class NoConfirmedTransactionError(DomainError):
    code = "no_confirmed_transaction"
    message = "Un avis demande une prestation confirmée dans cette boutique."
    status_code = 403


class ReviewExistsError(DomainError):
    code = "review_exists"
    message = "Vous avez déjà donné votre avis sur cette prestation."
    status_code = 409


class DisputeOpenError(DomainError):
    code = "dispute_open"
    message = "Vous contestez ce passage : attendez la décision pour donner un avis."
    status_code = 409


class ReviewWindowClosedError(DomainError):
    code = "review_window_closed"
    message = "Le délai pour donner un avis est dépassé."
    status_code = 409

    def __init__(self, days: int):
        unit = "jour" if days == 1 else "jours"
        super().__init__(f"Le délai de {days} {unit} pour donner un avis est dépassé.")


class ShopUnavailableError(DomainError):
    code = "shop_unavailable"
    message = "Cette boutique ne reçoit pas d'avis pour le moment."
    status_code = 409


class ReviewNotFoundError(DomainError):
    code = "not_found"
    message = "Ressource introuvable."
    status_code = 404


class InvalidReviewTransitionError(DomainError):
    code = "invalid_transition"
    message = "Ce changement d'état de l'avis n'est pas autorisé."
    status_code = 409


class AlreadyReportedError(DomainError):
    code = "already_reported"
    message = "Vous avez déjà signalé ce contenu."
    status_code = 409


class OwnContentError(DomainError):
    code = "own_content"
    message = "Vous ne pouvez pas signaler votre propre contenu."
    status_code = 403


class ReportTargetNotFoundError(DomainError):
    code = "not_found"
    message = "Ressource introuvable."
    status_code = 404
