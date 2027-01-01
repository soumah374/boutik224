"""Codes OTP : génération, hash HMAC, stockage Redis.

Deux sortes de codes, dans des entrées distinctes (BE-012-b) :

`otp:code:<phone_hash>:<id_hash>`  code envoyé par SMS, lié à la demande qui l'a produit
  hash       HMAC-SHA256(OTP_HASH_KEY, "<phone_hash>:<code>") en hexadécimal
  attempts   essais faux (à `OTP_MAX_ATTEMPTS`, l'entrée est supprimée)
  issued_at  horodatage Unix d'émission
`otp:team:<phone_hash>`            code généré par le personnel (un seul par numéro)
  mêmes champs, plus `ip:<ip_hash>` : essais faux de chaque source. Une source n'a que
  `OTP_MAX_ATTEMPTS` essais ; le code n'est détruit qu'à `ADMIN_OTP_CODE_MAX_ATTEMPTS`, pour
  qu'une source seule ne puisse pas le détruire.
`otp:codes:<phone_hash>`           index des demandes en attente, effacées à la première réussite

`<phone_hash>` et `<id_hash>` sont des empreintes HMAC (`core.crypto.blind_index`) : ni numéro ni
identifiant de demande en clair. TTL = OTP_TTL_SECONDS (5 min).

L'identifiant de la demande (`challenge_id`, 256 bits aléatoires) est remis au seul appelant de
`/auth/otp/` : sans lui, personne ne peut essayer le code reçu par SMS, ni donc le détruire.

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

import redis
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from apps.core.crypto import blind_index
from apps.core.redis_client import get_redis

CODE_DIGITS = 6
CODE_SPACE = 10**CODE_DIGITS
MIN_HASH_KEY_LENGTH = 32
MAX_WATCH_RETRIES = 10
CHALLENGE_ID_BYTES = 32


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


def new_challenge_id() -> str:
    """Identifiant opaque d'une demande de code : 43 caractères URL-safe."""
    return secrets.token_urlsafe(CHALLENGE_ID_BYTES)


def sms_code_key(phone_hash: str, challenge_id: str) -> str:
    return f"otp:code:{phone_hash}:{blind_index(challenge_id)}"


def team_code_key(phone_hash: str) -> str:
    return f"otp:team:{phone_hash}"


def _index_key(phone_hash: str) -> str:
    return f"otp:codes:{phone_hash}"


def code_hash(phone_hash: str, code: str) -> str:
    key = str(settings.OTP_HASH_KEY).encode()
    return hmac.new(key, f"{phone_hash}:{code}".encode(), hashlib.sha256).hexdigest()


def _write_entry(pipe: redis.client.Pipeline, key: str, phone_hash: str, code: str) -> None:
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


def store_sms_code(phone_hash: str, challenge_id: str, code: str) -> None:
    """Enregistre le code d'une demande, sans toucher aux autres codes du numéro."""
    key = sms_code_key(phone_hash, challenge_id)
    pipe = get_redis().pipeline(transaction=True)
    _write_entry(pipe, key, phone_hash, code)
    pipe.sadd(_index_key(phone_hash), key)
    pipe.expire(_index_key(phone_hash), int(settings.OTP_TTL_SECONDS))
    pipe.execute()


def store_team_code(phone_hash: str, code: str) -> None:
    """Remplace le code de l'équipe du numéro (et les essais de chaque source)."""
    pipe = get_redis().pipeline(transaction=True)
    _write_entry(pipe, team_code_key(phone_hash), phone_hash, code)
    pipe.execute()


def attach(scope: str, challenge_id: str, name: str, value: str) -> None:
    """Ajoute une donnée à un code en attente ; ne recrée jamais une entrée disparue."""
    key = sms_code_key(scope, challenge_id)
    with get_redis().pipeline() as pipe:
        for _ in range(MAX_WATCH_RETRIES):
            try:
                pipe.watch(key)
                if not pipe.exists(key):
                    return
                pipe.multi()
                pipe.hset(key, name, value)
                pipe.execute()
                return
            except redis.WatchError:
                continue
    raise redis.WatchError("Conflits répétés sur le code OTP.")


def read(scope: str, challenge_id: str, name: str) -> str | None:
    value = get_redis().hget(sms_code_key(scope, challenge_id), name)
    return None if value is None else str(value)


def has_team_code(phone_hash: str) -> bool:
    return bool(get_redis().exists(team_code_key(phone_hash)))


def is_pending(phone_hash: str, challenge_id: str) -> bool:
    """Vrai si le code de cette demande est encore utilisable (ni consommé, détruit ou expiré)."""
    return bool(get_redis().exists(sms_code_key(phone_hash, challenge_id)))


def discard_sms_code(phone_hash: str, challenge_id: str) -> None:
    """Supprime le code d'une demande, et lui seul (ex. : son SMS ne partira pas)."""
    get_redis().delete(sms_code_key(phone_hash, challenge_id))


def discard_all(phone_hash: str) -> None:
    """Supprime tous les codes en attente du numéro (compte supprimé)."""
    index = _index_key(phone_hash)
    pending = [str(key) for key in get_redis().smembers(index)]
    get_redis().delete(index, team_code_key(phone_hash), *pending)


def consume_sms_code(phone_hash: str, challenge_id: str, code: str) -> bool:
    """Essaie le code de la demande `challenge_id` ; voir `_consume`."""
    return _consume(
        sms_code_key(phone_hash, challenge_id),
        phone_hash,
        code,
        max_attempts=int(settings.OTP_MAX_ATTEMPTS),
    )


def consume_team_code(phone_hash: str, code: str, source: str) -> bool:
    """Essaie le code de l'équipe pour le compte de `source` (une IP) ; voir `_consume`."""
    return _consume(
        team_code_key(phone_hash),
        phone_hash,
        code,
        max_attempts=int(settings.ADMIN_OTP_CODE_MAX_ATTEMPTS),
        source_field=f"ip:{blind_index(source)}",
    )


def _consume(
    key: str, phone_hash: str, code: str, *, max_attempts: int, source_field: str | None = None
) -> bool:
    """Vérifie un code, en une opération atomique (WATCH / MULTI / EXEC).

    Vrai UNIQUEMENT si le code est correct et encore valide ; tous les codes en attente du numéro
    sont alors supprimés (usage unique : parmi plusieurs requêtes simultanées, une seule réussit,
    même avec deux codes différents). Un code faux incrémente `attempts` ; à `max_attempts`
    l'entrée est supprimée. Une source qui a épuisé ses essais n'est plus prise en compte : ni
    comparaison, ni écriture. Entrée absente, expirée ou corrompue : faux, sans rien créer.

    Si une entrée change entre la lecture et l'écriture, l'EXEC échoue et on relit : aucun essai
    n'est perdu ni compté deux fois. Après `MAX_WATCH_RETRIES` conflits, `redis.WatchError` (une
    `RedisError`) est propagée. La comparaison se fait en temps constant sur le hash HMAC.
    """
    index = _index_key(phone_hash)
    candidate = code_hash(phone_hash, code)
    with get_redis().pipeline() as pipe:
        for _ in range(MAX_WATCH_RETRIES):
            try:
                pipe.watch(key, index)
                stored = pipe.hgetall(key)
                if not stored:
                    return False
                if source_field and _to_int(stored.get(source_field)) >= int(
                    settings.OTP_MAX_ATTEMPTS
                ):
                    return False
                attempts = _to_int(stored.get("attempts"))
                expected = stored.get("hash")
                matches = (
                    bool(expected)
                    and attempts < max_attempts
                    and hmac.compare_digest(str(expected), candidate)
                )
                if matches:
                    others = [str(other) for other in pipe.smembers(index)]
                    pipe.multi()
                    pipe.delete(key, index, team_code_key(phone_hash), *others)
                elif not expected or attempts + 1 >= max_attempts:
                    pipe.multi()
                    pipe.delete(key)
                else:
                    pipe.multi()
                    pipe.hincrby(key, "attempts", 1)
                    if source_field:
                        pipe.hincrby(key, source_field, 1)
                pipe.execute()
                return matches
            except redis.WatchError:
                continue
    raise redis.WatchError("Conflits répétés sur le code OTP.")


def _to_int(value: object) -> int:
    try:
        return int(str(value or 0))
    except ValueError:
        return 0
