"""Code de passage envoyé par SMS : tirage, hachage et texte du message (BE-033).

Le hash est un HMAC (`OTP_HASH_KEY`) d'un message préfixé et lié à la transaction : il n'a jamais
la forme d'un code de connexion (`<empreinte>:<code>`), et un code ne vaut que pour sa ligne.
"""

import hashlib
import hmac
import re
import secrets
import unicodedata

from django.conf import settings

CODE_DIGITS = 6
MAX_NAME_LENGTH = 30
FALLBACK_NAME = "votre commercant"
_DOMAIN = "trust:visit-code:v1"
_FORBIDDEN = re.compile(r"[^A-Za-z0-9' &-]+")
# 4 chiffres et plus : ni faux code ni numéro à rappeler glissés dans le nom.
_LONG_NUMBER = re.compile(r"\d(?:[ '&-]*\d){3,}")


def generate_code() -> str:
    return f"{secrets.randbelow(10**CODE_DIGITS):0{CODE_DIGITS}d}"


def code_hash(transaction_id: int, phone_hash: str, code: str) -> str:
    material = f"{_DOMAIN}:{transaction_id}:{phone_hash}:{code}".encode()
    return hmac.new(str(settings.OTP_HASH_KEY).encode(), material, hashlib.sha256).hexdigest()


def sms_safe_name(name: str) -> str:
    """Nom de vitrine réduit à l'ASCII (GSM-7) sans ponctuation : ni lien (pas de `.`, `/`, `:`),
    ni ligne ajoutée, ni long nombre."""
    plain = unicodedata.normalize("NFKD", name.replace("’", "'"))
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    plain = _LONG_NUMBER.sub(" ", _FORBIDDEN.sub(" ", plain))
    return " ".join(plain.split())[:MAX_NAME_LENGTH].strip() or FALLBACK_NAME


def sms_text(code: str, shop_name: str) -> str:
    """Un seul SMS (160 caractères GSM-7 au plus)."""
    return (
        f'Boutik224 : code {code} pour confirmer votre passage chez "{sms_safe_name(shop_name)}". '
        "Valable 24 h. Donnez-le seulement si vous y etiez."
    )
