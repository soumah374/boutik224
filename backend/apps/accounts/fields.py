"""Champ téléphone chiffré au repos.

Python : le numéro E.164 en clair (`+224622123456`). Base : un jeton Fernet (nonce aléatoire,
donc différent à chaque écriture). Conséquence importante : on ne peut PAS filtrer sur ce
champ ; toute recherche passe par l'empreinte (`User.phone_hash`, voir `UserManager`).
"""

from __future__ import annotations

from typing import Any

from django import forms
from django.core.exceptions import FieldError
from django.db import models

from apps.core.crypto import decrypt, encrypt

from .phone import normalize_phone


class EncryptedPhoneField(models.TextField):
    description = "Numéro de téléphone guinéen chiffré au repos"
    # Repère pour la commande `rotate_encryption_keys` (parcourt les champs chiffrés).
    encrypted_at_rest = True

    def from_db_value(self, value: str | None, expression: Any, connection: Any) -> str | None:
        return None if value is None else decrypt(value)

    def to_python(self, value: Any) -> Any:
        if value is None:
            return None
        return normalize_phone(value)

    def get_prep_value(self, value: Any) -> Any:
        if value is None:
            return None
        return encrypt(normalize_phone(value))

    def get_lookup(self, lookup_name: str) -> Any:
        raise FieldError(
            "Recherche impossible sur un champ chiffré : utiliser l'empreinte "
            "(User.objects.get_by_natural_key ou phone_hash)."
        )

    def formfield(self, **kwargs: Any) -> Any:
        defaults = {
            "form_class": forms.CharField,
            "widget": forms.TextInput(attrs={"inputmode": "tel", "autocomplete": "tel"}),
        }
        return super().formfield(**{**defaults, **kwargs})


class EncryptedEmailField(models.TextField):
    """Adresse e-mail chiffrée au repos ; la recherche passe par `User.email_hash`."""

    description = "Adresse e-mail chiffrée au repos"
    encrypted_at_rest = True

    def from_db_value(self, value: str | None, expression: Any, connection: Any) -> str | None:
        return None if value is None else decrypt(value)

    def get_prep_value(self, value: Any) -> Any:
        return None if value is None else encrypt(str(value))

    def get_lookup(self, lookup_name: str) -> Any:
        if lookup_name == "isnull":  # la contrainte « adresse complète »
            return super().get_lookup(lookup_name)
        raise FieldError("Recherche impossible sur un champ chiffré : utiliser email_hash.")
