"""QR code et lien court de la vitrine (F-12) : jeton signé, code court, images, URL publiques.

Deux éléments distincts, de portée différente :

- le **code court** (`Shop.short_code`) : identifiant public aléatoire du lien de partage
  `{PUBLIC_BASE_URL}/s/<code>/`. Il ne donne aucun droit (il mène à la vitrine publique) et reste
  STABLE après rotation : il est imprimé, partagé en ligne, et ne doit pas casser ;
- le **jeton du QR** : `<id vitrine>.<version>.<signature>`, signé en HMAC-SHA256 avec la clé
  dédiée `SHOP_QR_SIGNING_KEY`. Sa validité exige la signature ET `version == Shop.qr_version` :
  la rotation incrémente la version, ce qui révoque d'un coup tous les jetons précédents. Le QR
  encode `{PUBLIC_BASE_URL}/q/<jeton>/`.

Les URL publiques viennent de `settings.PUBLIC_BASE_URL`, jamais de l'en-tête Host.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import io
import re
import secrets

import segno
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

SHORT_CODE_LENGTH = 8
# Sans 0/o, 1/l/i : lisible à voix haute et sur un support imprimé.
SHORT_CODE_ALPHABET = "23456789abcdefghjkmnpqrstuvwxyz"
MIN_KEY_LENGTH = 32
QR_ERROR_LEVEL = "m"
QR_SCALE = 8
QR_BORDER = 4

_SIGNATURE_BYTES = 16
_TOKEN_PATTERN = re.compile(r"(\d{1,18})\.(\d{1,9})\.([A-Za-z0-9_-]{22})")
IMAGE_CONTENT_TYPES = {"png": "image/png", "svg": "image/svg+xml"}


def check_configuration() -> None:
    """Échoue explicitement au démarrage si la clé de signature est faible ou réutilisée."""
    key = str(getattr(settings, "SHOP_QR_SIGNING_KEY", ""))
    if len(key) < MIN_KEY_LENGTH:
        raise ImproperlyConfigured(
            f"SHOP_QR_SIGNING_KEY doit contenir au moins {MIN_KEY_LENGTH} caractères."
        )
    others = ("SECRET_KEY", "OTP_HASH_KEY", "BLIND_INDEX_KEY", "JWT_SIGNING_KEY")
    if any(key == str(getattr(settings, name, "")) for name in others):
        raise ImproperlyConfigured(
            "SHOP_QR_SIGNING_KEY doit être distincte des autres clés (SECRET_KEY, OTP_HASH_KEY, "
            "BLIND_INDEX_KEY, JWT_SIGNING_KEY)."
        )


def generate_short_code() -> str:
    return "".join(secrets.choice(SHORT_CODE_ALPHABET) for _ in range(SHORT_CODE_LENGTH))


def unique_short_code() -> str:
    """Code court non utilisé (la contrainte d'unicité reste le garde-fou final)."""
    from .models import Shop

    while True:
        code = generate_short_code()
        if not Shop.objects.filter(short_code=code).exists():
            return code


def _signature(shop_id: int, version: int) -> str:
    key = str(settings.SHOP_QR_SIGNING_KEY).encode()
    message = f"shop-qr:v1:{shop_id}.{version}".encode()
    digest = hmac.new(key, message, hashlib.sha256).digest()[:_SIGNATURE_BYTES]
    return base64.urlsafe_b64encode(digest).decode().rstrip("=")


def make_token(shop_id: int, version: int) -> str:
    return f"{shop_id}.{version}.{_signature(shop_id, version)}"


def read_token(token: str) -> tuple[int, int] | None:
    """(id de vitrine, version) si le format et la signature sont valides, sinon None.

    Ne consulte pas la base : l'appelant doit encore comparer la version à `Shop.qr_version`.
    """
    match = _TOKEN_PATTERN.fullmatch(token)
    if match is None:
        return None
    shop_id, version = int(match[1]), int(match[2])
    if not hmac.compare_digest(match[3], _signature(shop_id, version)):
        return None
    return shop_id, version


def short_url(code: str) -> str:
    return f"{_base()}/s/{code}/"


def qr_url(shop_id: int, version: int) -> str:
    return f"{_base()}/q/{make_token(shop_id, version)}/"


def shop_page_url(shop_id: int) -> str:
    return f"{_base()}/shops/{shop_id}"


def _base() -> str:
    return str(settings.PUBLIC_BASE_URL).rstrip("/")


def render_image(url: str, kind: str) -> bytes:
    """Image du QR (`png` ou `svg`), générée localement (aucun service externe)."""
    buffer = io.BytesIO()
    segno.make(url, error=QR_ERROR_LEVEL).save(buffer, kind=kind, scale=QR_SCALE, border=QR_BORDER)
    return buffer.getvalue()
