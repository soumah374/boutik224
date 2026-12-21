"""Codes OTP : génération, hash HMAC, stockage Redis.

Structure Redis (hash) à `otp:code:<phone_hash>` où `<phone_hash>` est l'empreinte HMAC du numéro
E.164 (`core.crypto.blind_index`) : jamais le numéro en clair.
  hash       HMAC-SHA256(OTP_HASH_KEY, "<phone_hash>:<code>") en hexadécimal
  attempts   tentatives de vérification déjà faites (0 à l'émission ; incrémenté par BE-012)
  issued_at  horodatage Unix d'émission
TTL = OTP_TTL_SECONDS (5 min). Une nouvelle demande remplace entièrement l'entrée (code ET
compteur), de sorte qu'une redemande ne rend pas les anciens codes valides.

Pourquoi un HMAC à clé secrète et non un SHA-256 nu : l'espace des codes est de 10^6 ; un
SHA-256 se casse en une fraction de seconde par énumération si Redis fuit. Avec la clé (hors de
Redis, dans l'environnement), la fuite seule de Redis ne permet pas de retrouver le code.
Lier le hash à l'empreinte du numéro interdit de rejouer un hash copié d'un autre compte.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from apps.core.redis_client import get_redis

CODE_DIGITS = 6
CODE_SPACE = 10**CODE_DIGITS
MIN_HASH_KEY_LENGTH = 32
MAX_WATCH_RETRIES = 10


def check_configuration() -> None:
    """Échoue explicitement au démarrage si `OTP_HASH_KEY` est faible ou réutilisée."""
    key = str(getattr(settings, "OTP_HASH_KEY", ""))
    if len(key) < MIN_HASH_KEY_LENGTH:
        raise ImproperlyConfigured(
            f"OTP_HASH_KEY doit contenir au moins {MIN_HASH_KEY_LENGTH} caractères."
        )
    if key == str(getattr(settings, "BLIND_INDEX_KEY", "")):
        raise ImproperlyConfigured("OTP_HASH_KEY doit être distincte de BLIND_INDEX_KEY.")


def generate_code() -> str:
    """Code à 6 chiffres tiré avec `secrets` (CSPRNG), zéros initiaux conservés."""
    return f"{secrets.randbelow(CODE_SPACE):0{CODE_DIGITS}d}"


def code_key(phone_hash: str) -> str:
    return f"otp:code:{phone_hash}"


def code_hash(phone_hash: str, code: str) -> str:
    key = str(settings.OTP_HASH_KEY).encode()
    return hmac.new(key, f"{phone_hash}:{code}".encode(), hashlib.sha256).hexdigest()


def store_code(phone_hash: str, code: str) -> None:
    """Remplace atomiquement l'entrée du numéro (suppression, écriture, TTL en une transaction)."""
    key = code_key(phone_hash)
    pipe = get_redis().pipeline(transaction=True)
    pipe.delete(key)
    pipe.hset(
        key,
        mapping={
            "hash": code_hash(phone_hash, code),
            "attempts": 0,
            "issued_at": int(time.time()),
        },
    )
    pipe.expire(key, int(settings.OTP_TTL_SECONDS))
    pipe.execute()


def discard_code(phone_hash: str) -> None:
    get_redis().delete(code_key(phone_hash))


def consume_attempt(phone_hash: str, code: str) -> bool:
    """Vérifie un code en une opération atomique (squelette : implémenté au passage au vert)."""
    return False
