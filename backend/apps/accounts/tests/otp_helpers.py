import hashlib
import hmac
import re

from django.conf import settings

from apps.core.crypto import blind_index
from apps.core.redis_client import get_redis

URL = "/api/v1/auth/otp/"
PHONE = "+224622123456"
OTHER_PHONE = "+224622654321"
PHONE_VARIANTS = ["+224622123456", "622 12 34 56", "00224 622 12 34 56", "(+224) 622-12-34-56"]
_CODE = re.compile(r"(?<!\d)(\d{6})(?!\d)")


def request_otp(client, phone=PHONE, ip="10.1.1.1", **extra):
    return client.post(URL, {"phone": phone}, format="json", REMOTE_ADDR=ip, **extra)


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
        elif kind == "string":
            parts.append(str(redis_client.get(key)))
    return "\n".join(parts)
