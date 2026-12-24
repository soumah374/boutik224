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
