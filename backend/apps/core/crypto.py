"""Chiffrement des champs sensibles et empreintes (squelette, comportement à implémenter)."""

from __future__ import annotations


def encrypt(plaintext: str) -> str:
    return plaintext


def decrypt(token: str) -> str:
    return token


def blind_index(value: str) -> str:
    return value


class DecryptionError(Exception):
    pass


def reencrypt(token: str) -> str:
    return token


def check_configuration() -> None:
    return None
