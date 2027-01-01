import hashlib
import hmac
import re

from django.conf import settings

from apps.accounts.phone import PhoneNumberError, normalize_phone
from apps.core.crypto import blind_index
from apps.core.redis_client import get_redis
from apps.core.tests.log_helpers import without_redis_noise

URL = "/api/v1/auth/otp/"
PHONE = "+224622123456"
OTHER_PHONE = "+224622654321"
PHONE_VARIANTS = ["+224622123456", "622 12 34 56", "00224 622 12 34 56", "(+224) 622-12-34-56"]
_CODE = re.compile(r"(?<!\d)(\d{6})(?!\d)")


# « Dernière demande de ce client pour ce numéro » : ce que fait le frontend (BE-012-b).
LAST = object()


def _number(phone) -> str:
    try:
        return normalize_phone(phone)
    except PhoneNumberError:
        return str(phone)


def request_otp(client, phone=PHONE, ip="10.1.1.1", **extra):
    response = client.post(URL, {"phone": phone}, format="json", REMOTE_ADDR=ip, **extra)
    if response.status_code == 202:
        client.__dict__.setdefault("challenges", {})[_number(phone)] = response.json().get(
            "challenge_id"
        )
    return response


def challenge_of(client, phone=PHONE):
    """Identifiant de la dernière demande acceptée de ce client pour ce numéro, ou None."""
    return client.__dict__.get("challenges", {}).get(_number(phone))


def code_in(message: str) -> str:
    match = _CODE.search(message)
    assert match, f"aucun code à 6 chiffres dans : {message!r}"
    return match.group(1)


def expected_hash(phone: str, code: str, key: str | None = None) -> str:
    material = f"{blind_index(phone)}:{code}".encode()
    return hmac.new((key or settings.OTP_HASH_KEY).encode(), material, hashlib.sha256).hexdigest()


def all_redis_content() -> str:
    """Toutes les clés et valeurs Redis, à plat (pour y chercher des fuites)."""
    redis_client = get_redis()
    parts: list[str] = []
    for raw_key in redis_client.keys("*"):
        key = str(raw_key)
        parts.append(key)
        kind = redis_client.type(key)
        if kind == "hash":
            parts.extend(f"{k!s}={v!s}" for k, v in redis_client.hgetall(key).items())
        elif kind == "set":
            parts.extend(str(member) for member in redis_client.smembers(key))
        elif kind == "string":
            parts.append(str(redis_client.get(key)))
    # Les empreintes des clés et des valeurs contiennent n'importe quelle suite de chiffres.
    return without_redis_noise("\n".join(parts))


# --------------------------------------------------------- vérification (BE-012)
VERIFY_URL = "/api/v1/auth/verify/"
DEVICE = "0b6f3c1e-8a52-4d0a-9c1b-2f7e5a4d9c11"
OTHER_DEVICE = "7d1c2a9e-3b4f-4e65-8a07-5c9d1e2f3a4b"


def verify_otp(
    client, code, phone=PHONE, device_id=DEVICE, ip="10.2.2.2", challenge_id=LAST, **extra
):
    """`challenge_id=None` : parcours du code donné par l'équipe (aucun identifiant envoyé)."""
    body = {"phone": phone, "code": code, "device_id": device_id}
    if challenge_id is LAST:
        challenge_id = challenge_of(client, phone)
    if challenge_id is not None:
        body["challenge_id"] = challenge_id
    body.update(extra.pop("body", {}))
    return client.post(VERIFY_URL, body, format="json", REMOTE_ADDR=ip, **extra)


def issue_code(client, sms_outbox, phone=PHONE, ip="10.1.1.1") -> str:
    """Demande un code (faux fournisseur SMS) et le renvoie : le client le lit dans le SMS."""
    assert request_otp(client, phone, ip=ip).status_code == 202
    return code_in(sms_outbox[-1].message)


def wrong_code(code: str) -> str:
    return "000000" if code != "000000" else "111111"


def sms_keys(phone=PHONE) -> list[str]:
    return [str(key) for key in get_redis().keys(f"otp:code:{blind_index(phone)}:*")]


def sms_key(phone=PHONE, challenge_id=None) -> str:
    """Clé de la demande `challenge_id`, ou de l'unique demande en attente du numéro."""
    if challenge_id is not None:
        return f"otp:code:{blind_index(phone)}:{blind_index(challenge_id)}"
    keys = sms_keys(phone)
    assert len(keys) == 1, keys
    return keys[0]


def team_key(phone=PHONE) -> str:
    return f"otp:team:{blind_index(phone)}"


def stored_entry(phone=PHONE, challenge_id=None) -> dict:
    """Entrée du code SMS (la seule en attente si `challenge_id` est omis) ; {} si aucune."""
    if challenge_id is None and not sms_keys(phone):
        return {}
    return get_redis().hgetall(sms_key(phone, challenge_id))


def team_entry(phone=PHONE) -> dict:
    return get_redis().hgetall(team_key(phone))


def comparable_headers(response) -> dict:
    return {k: v for k, v in response.headers.items() if k.lower() != "x-request-id"}
