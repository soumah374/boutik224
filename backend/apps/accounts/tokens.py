"""Jetons JWT (djangorestframework-simplejwt) liés à un appareil.

Choix : registre maison plutôt que `token_blacklist`. Chaque `Device` porte le `jti` du SEUL
refresh valide de l'appareil (`Device.refresh_jti`) ; le refresh et l'access portent la claim
`device` (clé primaire de l'appareil). Avantages : une reconnexion remplace l'ancien refresh sans
écrire dans une table `OutstandingToken` qui grossit à chaque émission ; la validité se vérifie
par une seule lecture (`jti` égal à celui de l'appareil, appareil non révoqué) ; la déconnexion
est `Device.revoke()`. Algorithme HS256, clé dédiée `JWT_SIGNING_KEY` (jamais `SECRET_KEY`).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.utils import timezone
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.utils import datetime_to_epoch

if TYPE_CHECKING:
    from .models import Device, User

DEVICE_CLAIM = "device"
MIN_SIGNING_KEY_LENGTH = 32
ALLOWED_ALGORITHMS = {"HS256", "HS384", "HS512"}


@dataclass(frozen=True)
class IssuedTokens:
    access: str
    refresh: str
    refresh_jti: str
    access_expires_in: int
    refresh_expires_in: int


def check_configuration() -> None:
    """Échoue explicitement au démarrage si la clé ou l'algorithme JWT sont inadaptés."""
    config = settings.SIMPLE_JWT
    key = str(config.get("SIGNING_KEY") or "")
    if len(key) < MIN_SIGNING_KEY_LENGTH:
        raise ImproperlyConfigured(
            f"JWT_SIGNING_KEY doit contenir au moins {MIN_SIGNING_KEY_LENGTH} caractères."
        )
    others = ("SECRET_KEY", "OTP_HASH_KEY", "BLIND_INDEX_KEY")
    if any(key == str(getattr(settings, name, "")) for name in others):
        raise ImproperlyConfigured(
            "JWT_SIGNING_KEY doit être distincte de DJANGO_SECRET_KEY, OTP_HASH_KEY "
            "et BLIND_INDEX_KEY."
        )
    if config.get("ALGORITHM") not in ALLOWED_ALGORITHMS:
        raise ImproperlyConfigured("SIMPLE_JWT['ALGORITHM'] doit être HS256, HS384 ou HS512.")


def issue_tokens(user: User, device: Device, *, at: datetime | None = None) -> IssuedTokens:
    """Émet un couple access/refresh pour l'appareil ; l'appelant enregistre `refresh_jti`.

    `at` est l'instant d'émission du refresh (`iat`, expiration) : à la rotation, celui qui est
    enregistré sur l'appareil, pour pouvoir reconstruire le même jeton.
    """
    moment = at or timezone.now()
    return _serialize(_build_refresh(user, device, issued_at=moment), now=moment)


def reissue_tokens(user: User, device: Device, *, jti: str, issued_at: datetime) -> IssuedTokens:
    """Reconstruit le refresh COURANT (mêmes claims, même expiration) avec un access neuf.

    Aucun jeton n'est stocké : `jti` et instant de la rotation suffisent.
    """
    refresh = _build_refresh(user, device, issued_at=issued_at)
    refresh[api_settings.JTI_CLAIM] = jti
    return _serialize(refresh, now=timezone.now())


def _build_refresh(user: User, device: Device, *, issued_at: datetime) -> RefreshToken:
    refresh = RefreshToken.for_user(user)
    refresh.set_iat(at_time=issued_at)
    refresh.set_exp(from_time=issued_at)
    refresh[DEVICE_CLAIM] = device.pk
    return refresh


def _serialize(refresh: RefreshToken, *, now: datetime) -> IssuedTokens:
    # `iat` n'est pas recopié du refresh : même rejoué, l'access est daté de son émission.
    access = refresh.access_token
    return IssuedTokens(
        access=str(access),
        refresh=str(refresh),
        refresh_jti=str(refresh[api_settings.JTI_CLAIM]),
        access_expires_in=int(api_settings.ACCESS_TOKEN_LIFETIME.total_seconds()),
        refresh_expires_in=int(refresh["exp"]) - datetime_to_epoch(now),
    )
