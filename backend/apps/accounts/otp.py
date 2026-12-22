"""Codes OTP : génération, hash HMAC, stockage Redis.

Structure Redis (hash) à `otp:code:<phone_hash>` où `<phone_hash>` est l'empreinte HMAC du numéro
E.164 (`core.crypto.blind_index`) : jamais le numéro en clair.
  hash       HMAC-SHA256(OTP_HASH_KEY, "<phone_hash>:<code>") en hexadécimal
  attempts   tentatives de vérification déjà faites (0 à l'émission ; incrémenté par BE-012)
  issued_at  horodatage Unix d'émission
  origin     « admin » si le code a été généré depuis le back-office (BE-014-b), absent sinon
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
from dataclasses import dataclass
from typing import Any

import redis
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


ADMIN_ORIGIN = "admin"


@dataclass(frozen=True)
class Consumption:
    """Résultat d'une vérification : code prouvé ou non, et son origine."""

    matched: bool
    admin_issued: bool = False


def store_code(phone_hash: str, code: str, *, admin_issued: bool = False) -> None:
    """Remplace atomiquement l'entrée du numéro (suppression, écriture, TTL en une transaction)."""
    key = code_key(phone_hash)
    pipe = get_redis().pipeline(transaction=True)
    pipe.delete(key)
    entry: dict[Any, Any] = {
        "hash": code_hash(phone_hash, code),
        "attempts": 0,
        "issued_at": int(time.time()),
    }
    if admin_issued:
        entry["origin"] = ADMIN_ORIGIN
    pipe.hset(key, mapping=entry)
    pipe.expire(key, int(settings.OTP_TTL_SECONDS))
    pipe.execute()


def has_admin_code(phone_hash: str) -> bool:
    """Vrai si un code généré depuis l'admin est encore en attente pour ce numéro."""
    return get_redis().hget(code_key(phone_hash), "origin") == ADMIN_ORIGIN


def discard_code(phone_hash: str, code: str | None = None) -> None:
    """Supprime le code du numéro ; avec `code`, seulement si c'est toujours celui-là.

    Un envoi SMS qui échoue ne doit pas effacer un code émis entre-temps (autre demande, ou
    génération depuis le back-office).
    """
    if code is None:
        get_redis().delete(code_key(phone_hash))
    else:
        discard_if_current(phone_hash, code)


def is_current_code(phone_hash: str, code: str) -> bool:
    """Vrai si `code` est le code valide du numéro (non remplacé, non expiré)."""
    stored = get_redis().hget(code_key(phone_hash), "hash")
    return bool(stored) and hmac.compare_digest(str(stored), code_hash(phone_hash, code))


def discard_if_current(phone_hash: str, code: str) -> None:
    """Supprime l'entrée du numéro seulement si elle correspond encore à `code`.

    Évite qu'un envoi abandonné n'efface le code d'une demande plus récente (WATCH / MULTI).
    """
    key = code_key(phone_hash)
    candidate = code_hash(phone_hash, code)
    with get_redis().pipeline() as pipe:
        for _ in range(MAX_WATCH_RETRIES):
            try:
                pipe.watch(key)
                stored = pipe.hget(key, "hash")
                if not stored or not hmac.compare_digest(str(stored), candidate):
                    pipe.unwatch()
                    return
                pipe.multi()
                pipe.delete(key)
                pipe.execute()
                return
            except redis.WatchError:
                continue
    raise redis.WatchError("Conflits répétés sur le code OTP.")


def consume_attempt(phone_hash: str, code: str) -> bool:
    """Comme `consume`, sans l'origine du code."""
    return consume(phone_hash, code).matched


def consume(phone_hash: str, code: str) -> Consumption:
    """Vérifie le code du numéro, en une opération atomique (WATCH / MULTI / EXEC).

    `matched` est vrai UNIQUEMENT si le code est correct et encore valide ; l'entrée est alors
    supprimée (usage unique : parmi plusieurs requêtes simultanées, une seule réussit). Un code faux
    incrémente `attempts` ; à `OTP_MAX_ATTEMPTS` échecs l'entrée est supprimée (le bon code est
    ensuite refusé). Entrée absente, expirée ou corrompue : faux, sans rien créer.

    Lecture et écriture sont liées par WATCH : si l'entrée change entre les deux (autre requête,
    nouvelle demande de code), l'EXEC échoue et on relit : aucun essai n'est perdu ni compté deux
    fois. Après `MAX_WATCH_RETRIES` conflits, `redis.WatchError` (une `RedisError`) est propagée.
    La comparaison se fait en temps constant sur le hash HMAC.
    """
    key = code_key(phone_hash)
    candidate = code_hash(phone_hash, code)
    max_attempts = int(settings.OTP_MAX_ATTEMPTS)
    with get_redis().pipeline() as pipe:
        for _ in range(MAX_WATCH_RETRIES):
            try:
                pipe.watch(key)
                stored = pipe.hgetall(key)
                if not stored:
                    pipe.unwatch()
                    return Consumption(matched=False)
                attempts = _to_int(stored.get("attempts"))
                expected = stored.get("hash")
                matches = (
                    bool(expected)
                    and attempts < max_attempts
                    and hmac.compare_digest(str(expected), candidate)
                )
                pipe.multi()
                if matches or not expected or attempts + 1 >= max_attempts:
                    pipe.delete(key)
                else:
                    pipe.hincrby(key, "attempts", 1)
                pipe.execute()
                return Consumption(matches, stored.get("origin") == ADMIN_ORIGIN)
            except redis.WatchError:
                continue
    raise redis.WatchError("Conflits répétés sur le code OTP.")


def _to_int(value: object) -> int:
    try:
        return int(str(value or 0))
    except ValueError:
        return 0
