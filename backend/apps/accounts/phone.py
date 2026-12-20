"""Normalisation des téléphones (squelette, comportement à implémenter)."""

from __future__ import annotations

from django.core.exceptions import ValidationError


class PhoneNumberError(ValidationError):
    pass


def normalize_phone(raw: str | None) -> str:
    return (raw or "").strip()


def mask_phone(phone: str | None) -> str:
    return phone or ""
