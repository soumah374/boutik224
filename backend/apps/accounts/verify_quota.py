"""Clés Redis des quotas de POST /auth/verify/ (BE-012-a). Seuls les échecs restent comptés.

Trois compteurs, réservés avant la vérification et remboursés après un succès :
  otp:verify:quota:ip:<ip>                  échecs d'une IP, tous numéros confondus
  otp:verify:fail:<phone_hash>:<ip>         échecs d'une IP sur un numéro, codes reçus par SMS
  otp:verify:team:<phone_hash>:<ip>         échecs d'une IP sur un numéro, code donné par l'équipe :
                                            les deux parcours ne se bloquent pas l'un l'autre
`otp:verify:fails:<phone_hash>` liste les clés par numéro, pour que le personnel puisse les
effacer en générant un code. Numéro et IP n'apparaissent que sous forme d'empreinte HMAC.
"""

from __future__ import annotations

from apps.core.client_ip import ip_bucket
from apps.core.crypto import blind_index
from apps.core.rate_limit import refund
from apps.core.redis_client import get_redis


def ip_key(client_ip: str) -> str:
    return f"otp:verify:quota:ip:{blind_index(ip_bucket(client_ip))}"


def number_ip_key(phone_hash: str, client_ip: str) -> str:
    return f"otp:verify:fail:{phone_hash}:{blind_index(ip_bucket(client_ip))}"


def team_ip_key(phone_hash: str, client_ip: str) -> str:
    return f"otp:verify:team:{phone_hash}:{blind_index(ip_bucket(client_ip))}"


def _index_key(phone_hash: str) -> str:
    return f"otp:verify:fails:{phone_hash}"


def track(phone_hash: str, key: str, *, window_seconds: int) -> None:
    """Indexe un compteur du numéro ; l'index survit toujours au plus récent d'entre eux."""
    pipe = get_redis().pipeline(transaction=True)
    pipe.sadd(_index_key(phone_hash), key)
    pipe.expire(_index_key(phone_hash), window_seconds)
    pipe.execute()


def release(key: str, *, window_seconds: int) -> None:
    refund(key, window_seconds=window_seconds)


def reset_number(phone_hash: str) -> None:
    """Efface les échecs par IP d'un numéro (pas le quota global de chaque IP)."""
    index = _index_key(phone_hash)
    keys = [str(key) for key in get_redis().smembers(index)]
    get_redis().delete(index, *keys)
