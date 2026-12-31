"""Erreurs métier des paiements (format d'erreur unique de l'API)."""

from apps.core.exceptions import DomainError


class InvalidOrderTransitionError(DomainError):
    code = "invalid_transition"
    message = "Ce changement d'état n'est pas autorisé."
    status_code = 409


class PriceUnavailableError(DomainError):
    code = "price_unavailable"
    message = "Aucun tarif n'est disponible pour cette offre."
    status_code = 409


class BoostZoneConflictError(DomainError):
    """Une annonce n'a qu'une zone à la fois (BE-048)."""

    code = "boost_zone_conflict"
    message = "Cette annonce est déjà boostée dans une autre commune."
    status_code = 409


class RefundForbiddenError(DomainError):
    code = "permission_denied"
    message = "Réservé aux administrateurs."
    status_code = 403


class RefundNotDueError(DomainError):
    code = "refund_not_due"
    message = "Cette commande n'est pas à rembourser."
    status_code = 409


class IdempotencyConflictError(DomainError):
    code = "idempotency_conflict"
    message = "Cette clé d'idempotence a déjà servi pour une autre demande."
    status_code = 409


class InvalidOrderError(DomainError):
    """Règle entre champs : même forme qu'une erreur de validation (`details` par champ)."""

    code = "validation_error"
    message = "Données invalides."
    status_code = 400


class OrderAccountDeletedError(DomainError):
    """Compte supprimé pendant la requête (même réponse que pour la vitrine)."""

    code = "account_deleted"
    message = "Ce compte a été supprimé."
    status_code = 401


class OrderNotFoundError(DomainError):
    """Inconnue ou d'un autre compte : réponses indiscernables."""

    code = "not_found"
    message = "Non trouvé."
    status_code = 404


class OrderExpiredError(DomainError):
    code = "order_expired"
    message = "Le délai de paiement est dépassé. Créez une nouvelle commande."
    status_code = 409


class PaymentAmountMismatchError(DomainError):
    code = "amount_mismatch"
    message = "Le montant payé ne correspond pas à la commande."
    status_code = 400


class PaymentReferenceConflictError(DomainError):
    code = "payment_reference_conflict"
    message = "Cette référence opérateur ne correspond pas à la commande."
    status_code = 409


class ReceiptUnavailableError(DomainError):
    code = "receipt_unavailable"
    message = "Le reçu n'existe qu'une fois la commande payée."
    status_code = 409


class UnusableConfirmationError(DomainError):
    """Confirmation qu'on ne sait pas enregistrer (référence ou montant hors format)."""

    code = "unusable_confirmation"
    message = "Cette confirmation de paiement est inexploitable."
    status_code = 400


class OperatorUnavailableError(DomainError):
    code = "operator_unavailable"
    message = "Ce moyen de paiement n'est pas disponible pour le moment."
    status_code = 503


class OrderNotPayableError(DomainError):
    code = "order_not_payable"
    message = "Cette commande ne peut plus être payée."
    status_code = 409


class PaymentInitiationFailedError(DomainError):
    code = "payment_initiation_failed"
    message = "L'opérateur a refusé le paiement. Créez une nouvelle commande."
    status_code = 502


class PaymentInitiationUnknownError(DomainError):
    code = "payment_initiation_unknown"
    message = (
        "La réponse de l'opérateur n'est pas connue. Ne payez pas deux fois : attendez "
        "l'expiration de la commande avant d'en créer une autre."
    )
    status_code = 502


class PaymentUnconfirmedError(DomainError):
    """L'opérateur n'a pas confirmé la notification : il doit la renvoyer."""

    code = "payment_unconfirmed"
    message = "Le paiement n'est pas encore confirmé."
    status_code = 503


class PaymentStatusRefusedError(PaymentUnconfirmedError):
    """L'opérateur répond mais ne reconnaît pas la commande : même réponse d'API."""


class CurrencyMismatchError(DomainError):
    code = "currency_mismatch"
    message = "La devise du paiement ne correspond pas à la commande."
    status_code = 400


class InvalidNotificationTokenError(DomainError):
    """Jeton faux ou absent, commande inconnue : réponses indiscernables."""

    code = "invalid_notification_token"
    message = "Notification refusée."
    status_code = 401


class ForbiddenSourceError(DomainError):
    code = "forbidden_source"
    message = "Source refusée."
    status_code = 403


class UnreadableNotificationError(DomainError):
    code = "unreadable_notification"
    message = "Notification illisible."
    status_code = 400


class PayloadTooLargeError(DomainError):
    code = "payload_too_large"
    message = "Corps trop volumineux."
    status_code = 413


class InvalidTariffError(DomainError):
    code = "validation_error"
    message = "Données invalides."


class TariffConflictError(DomainError):
    code = "tariff_conflict"
    message = (
        "Un autre tarif de cette offre commence déjà à cet instant (même retiré) : "
        "choisissez une autre date."
    )
    status_code = 409


class TariffNotFoundError(DomainError):
    code = "not_found"
    message = "Ressource introuvable."
    status_code = 404


class TariffNotWithdrawableError(DomainError):
    code = "tariff_not_withdrawable"
    message = "Ce tarif est déjà remplacé : seul le tarif en vigueur ou à venir se retire."
    status_code = 409


class TariffsNotProfessionalError(DomainError):
    code = "not_professional"
    message = "Les prix des boosts sont réservés aux comptes professionnels."
    status_code = 403


class BoostNotProfessionalError(DomainError):
    code = "not_professional"
    message = "Seul un compte professionnel peut commander ou payer un boost."
    status_code = 403


class CommuneHasBoostsError(DomainError):
    code = "commune_has_boosts"
    message = (
        "Des boosts payés, en cours ou en attente de paiement visent cette commune : elle ne "
        "peut pas être désactivée tant qu'ils courent ou peuvent démarrer."
    )
    status_code = 409

    def __init__(self, count: int) -> None:
        super().__init__(details={"boosts": count})
