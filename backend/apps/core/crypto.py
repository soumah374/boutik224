"""Chiffrement authentifié des champs sensibles et empreintes (blind index).

- Chiffrement : Fernet (AES-128-CBC + HMAC-SHA256, nonce aléatoire) via MultiFernet. La
  PREMIÈRE clé de `settings.FIELD_ENCRYPTION_KEYS` chiffre ; toutes les clés déchiffrent.
  Rotation : ajouter la nouvelle clé en tête, déployer, lancer `manage.py rotate_encryption_keys`
  (rechiffre par lots), puis retirer l'ancienne clé.
- Empreinte : HMAC-SHA256 hexadécimal avec `settings.BLIND_INDEX_KEY`, clé DISTINCTE de celle
  de chiffrement. Déterministe, donc indexable et unique. Changer cette clé impose de
  recalculer toutes les empreintes avec `manage.py rebuild_phone_hashes` (aucune rotation
  « douce » possible).
Les clés viennent de l'environnement ; jamais de valeur dans le dépôt.
"""

from __future__ import annotations

import hashlib
import hmac

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

MIN_BLIND_INDEX_KEY_LENGTH = 32


class DecryptionError(Exception):
    """Jeton illisible : altéré, corrompu ou chiffré avec une clé retirée."""


def _keys() -> list[str]:
    return list(getattr(settings, "FIELD_ENCRYPTION_KEYS", []) or [])


def _multifernet() -> MultiFernet:
    keys = _keys()
    if not keys:
        raise ImproperlyConfigured("FIELD_ENCRYPTION_KEYS est vide.")
    return MultiFernet([Fernet(key.encode()) for key in keys])


class TokenExpiredError(DecryptionError):
    """Jeton authentique mais plus ancien que le TTL demandé."""


def encrypt(plaintext: str) -> str:
    return _multifernet().encrypt(plaintext.encode()).decode()


def decrypt(token: str, *, ttl: int | None = None) -> str:
    """Déchiffre un jeton ; avec `ttl` (secondes), refuse un jeton plus vieux."""
    fernet = _multifernet()
    try:
        return fernet.decrypt(token.encode(), ttl=ttl).decode()
    except InvalidToken:
        pass
    if ttl is not None:
        try:
            fernet.decrypt(token.encode())
        except InvalidToken:
            pass
        else:
            raise TokenExpiredError("Jeton chiffré expiré.")
    raise DecryptionError("Jeton chiffré illisible.")


def reencrypt(token: str) -> str:
    """Rechiffre un jeton avec la clé primaire (étape de rotation)."""
    try:
        return _multifernet().rotate(token.encode()).decode()
    except InvalidToken:
        raise DecryptionError("Jeton chiffré illisible.") from None


def is_encrypted_with_primary_key(token: str) -> bool:
    """Vrai si le jeton se déchiffre avec la seule clé principale (rotation déjà faite)."""
    keys = _keys()
    if not keys:
        raise ImproperlyConfigured("FIELD_ENCRYPTION_KEYS est vide.")
    try:
        Fernet(keys[0].encode()).decrypt(token.encode())
    except InvalidToken:
        return False
    return True


def blind_index(value: str) -> str:
    key = str(getattr(settings, "BLIND_INDEX_KEY", ""))
    return hmac.new(key.encode(), value.encode(), hashlib.sha256).hexdigest()


def check_configuration() -> None:
    """Échoue explicitement au démarrage si les clés sont absentes ou invalides."""
    keys = _keys()
    if not keys:
        raise ImproperlyConfigured("FIELD_ENCRYPTION_KEYS doit contenir au moins une clé Fernet.")
    for key in keys:
        try:
            Fernet(key.encode())
        except (ValueError, TypeError):
            raise ImproperlyConfigured(
                "FIELD_ENCRYPTION_KEYS contient une clé Fernet invalide "
                "(générer avec Fernet.generate_key())."
            ) from None
    blind = str(getattr(settings, "BLIND_INDEX_KEY", ""))
    if len(blind) < MIN_BLIND_INDEX_KEY_LENGTH:
        raise ImproperlyConfigured(
            f"BLIND_INDEX_KEY doit contenir au moins {MIN_BLIND_INDEX_KEY_LENGTH} caractères."
        )
