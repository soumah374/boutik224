"""Erreurs métier du back-office."""

from apps.core.exceptions import DomainError


class ContentNotFoundError(DomainError):
    code = "not_found"
    message = "Ressource introuvable."
    status_code = 404


class OwnContentError(DomainError):
    code = "own_content"
    message = "Vous ne pouvez pas décider de votre propre contenu."
    status_code = 403


class NothingToDecideError(DomainError):
    code = "nothing_to_decide"
    message = "Ce contenu n'a aucun signalement à traiter."
    status_code = 409
