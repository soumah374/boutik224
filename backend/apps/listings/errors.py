"""Erreurs métier des médias (format d'erreur unique de l'API)."""

from apps.core.exceptions import DomainError


class InvalidMediaTransitionError(DomainError):
    code = "invalid_transition"
    message = "Ce changement d'état n'est pas autorisé."
    status_code = 409


class UploadMissingError(DomainError):
    code = "upload_missing"
    message = "Le fichier n'a pas encore été envoyé."
    status_code = 409


class FileTooLargeError(DomainError):
    code = "file_too_large"
    message = "Le fichier dépasse la taille maximale autorisée."
    status_code = 400


class InvalidImageError(DomainError):
    code = "invalid_image"
    message = "Le fichier n'est pas une image JPEG, PNG ou WebP valide."
    status_code = 422


class NotProfessionalError(DomainError):
    """MVP : seuls les comptes professionnels envoient des médias (même critère que la vitrine)."""

    code = "not_professional"
    message = "Seul un compte professionnel peut envoyer des médias."
    status_code = 403


class InvalidListingTransitionError(DomainError):
    code = "invalid_transition"
    message = "Ce changement d'état n'est pas autorisé."
    status_code = 409


class ListingHiddenError(DomainError):
    """Annonce inconnue, supprimée ou non publique pour ce demandeur : réponses indiscernables."""

    code = "not_found"
    message = "Non trouvé."  # texte exact de la 404 de DRF
    status_code = 404


class NotListingOwnerError(DomainError):
    code = "not_owner"
    message = "Vous n'êtes pas le propriétaire de cette annonce."
    status_code = 403


class ListingNotProfessionalError(DomainError):
    code = "not_professional"
    message = "Seul un compte professionnel peut gérer des annonces."
    status_code = 403


class ListingAccountDeletedError(DomainError):
    """Compte supprimé pendant la requête (même réponse que pour la vitrine)."""

    code = "account_deleted"
    message = "Ce compte a été supprimé."
    status_code = 401


class ShopRequiredError(DomainError):
    code = "shop_required"
    message = "Créez d'abord votre vitrine."
    status_code = 409


class ShopClosedError(DomainError):
    code = "shop_closed"
    message = "La vitrine est fermée."
    status_code = 409


class ListingNotModifiableError(DomainError):
    code = "invalid_transition"
    message = "Une annonce archivée n'est plus modifiable."
    status_code = 409


class InvalidListingError(DomainError):
    """Règle entre champs : même forme qu'une erreur de validation (`details` par champ)."""

    code = "validation_error"
    message = "Données invalides."
    status_code = 400


class ListingPhotoLimitError(DomainError):
    code = "photo_limit"
    message = "Une annonce a 5 photos au plus."
    status_code = 400


class ListingMediaUnknownError(DomainError):
    """Média inconnu, supprimé ou à un autre compte : réponse identique."""

    code = "media_not_found"
    message = "Photo introuvable."
    status_code = 404


class ListingMediaNotReadyError(DomainError):
    code = "media_not_ready"
    message = "L'image est encore en cours de traitement."
    status_code = 409


class ListingMediaFailedError(DomainError):
    code = "media_failed"
    message = "Cette image a été refusée."
    status_code = 422


class ListingNotBoostableError(DomainError):
    code = "listing_not_boostable"
    message = "Seule une annonce publiée, dans une vitrine active, peut être boostée."
    status_code = 409


class ShopNotActiveError(DomainError):
    code = "shop_not_active"
    message = "Activez votre vitrine avant de publier."
    status_code = 409


class ListingLimitError(DomainError):
    code = "listing_limit"
    message = "Votre vitrine a atteint son nombre maximal d'annonces. Supprimez-en une."
    status_code = 409


class ListingSuspendedError(DomainError):
    """Le contenu jugé par la modération reste tel quel ; le retirer reste possible."""

    code = "listing_suspended"
    message = "Cette annonce est suspendue : vous pouvez seulement la supprimer."
    status_code = 409
