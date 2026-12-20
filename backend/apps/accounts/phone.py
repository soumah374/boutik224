"""Normalisation et validation des téléphones.

Règle produit (à confirmer, voir handoff BE-010) : Boutik224 est limité à la Guinée. Seuls
les numéros MOBILES guinéens (+224 6XX XX XX XX) sont acceptés : l'identité repose sur l'OTP
par SMS, donc un fixe ou un numéro étranger est refusé. Le format stocké est l'E.164.
La validation s'appuie sur `phonenumbers` (plan de numérotation officiel), pas sur une regex.
"""

from __future__ import annotations

import re

import phonenumbers
from django.core.exceptions import ValidationError

COUNTRY_CODE = 224
REGION = "GN"
_ALLOWED_CHARS = re.compile(r"^[\d\s().+-]+$")
_MOBILE_TYPES = {phonenumbers.PhoneNumberType.MOBILE}
INVALID_PHONE_MESSAGE = (
    "Numéro de téléphone invalide : saisissez un numéro mobile guinéen "
    "(par exemple 622 12 34 56 ou +224 622 12 34 56)."
)


class PhoneNumberError(ValidationError):
    """Numéro refusé. Le message ne contient jamais le numéro saisi."""

    def __init__(self) -> None:
        super().__init__(INVALID_PHONE_MESSAGE, code="invalid_phone")


def normalize_phone(raw: str | None) -> str:
    """Retourne le numéro au format E.164 (`+224622123456`) ou lève `PhoneNumberError`."""
    candidate = raw.strip() if isinstance(raw, str) else ""
    if not candidate or not _ALLOWED_CHARS.match(candidate):
        raise PhoneNumberError()
    try:
        number = phonenumbers.parse(candidate, REGION)
    except phonenumbers.NumberParseException:
        raise PhoneNumberError() from None
    if (
        number.country_code != COUNTRY_CODE
        or not phonenumbers.is_valid_number(number)
        or phonenumbers.number_type(number) not in _MOBILE_TYPES
    ):
        raise PhoneNumberError()
    return phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164)


def mask_phone(phone: str | None) -> str:
    """`+224622123456` -> `+224 ******56` (affichage admin, repr, logs)."""
    if not phone:
        return ""
    digits = phone[-2:]
    return f"+{COUNTRY_CODE} {'*' * 6}{digits}"
