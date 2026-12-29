"""Champ texte chiffré au repos (jetons d'appareils)."""

from __future__ import annotations

from typing import Any

from django.core.exceptions import FieldError
from django.db import models

from .crypto import decrypt, encrypt


class EncryptedTextField(models.TextField):
    """Clair en Python, jeton Fernet en base : la recherche passe par une empreinte à part."""

    description = "Texte chiffré au repos"
    # Repère pour la commande `rotate_encryption_keys`.
    encrypted_at_rest = True

    def from_db_value(self, value: str | None, expression: Any, connection: Any) -> str | None:
        return None if value is None else decrypt(value)

    def get_prep_value(self, value: Any) -> Any:
        return None if value is None else encrypt(str(value))

    def get_lookup(self, lookup_name: str) -> Any:
        raise FieldError("Recherche impossible sur un champ chiffré : utiliser l'empreinte.")
