"""Secrets remis par un opérateur de paiement (jeton d'interrogation, page de paiement)."""

from __future__ import annotations

from typing import Any

from django.core.exceptions import FieldError
from django.db import models

from apps.core.crypto import decrypt, encrypt


class EncryptedSecretField(models.TextField):
    """Chiffré au repos. Chaîne en Python, NULL en base quand elle est vide ; aucune recherche
    par valeur (le chiffrement n'est pas déterministe : passer par une empreinte)."""

    description = "Secret chiffré au repos"
    encrypted_at_rest = True  # repris par `rotate_encryption_keys`

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **{**kwargs, "null": True, "blank": True, "default": ""})

    def from_db_value(self, value: str | None, expression: Any, connection: Any) -> str:
        return "" if value is None else decrypt(value)

    def get_prep_value(self, value: Any) -> str | None:
        return encrypt(str(value)) if value else None

    def get_lookup(self, lookup_name: str) -> Any:
        if lookup_name != "isnull":
            raise FieldError("Recherche impossible sur un champ chiffré.")
        return super().get_lookup(lookup_name)
