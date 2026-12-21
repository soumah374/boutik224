"""Services du module accounts."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass

import redis
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.core.client_ip import ip_bucket
from apps.core.crypto import blind_index
from apps.core.exceptions import RateLimitedError
from apps.core.rate_limit import hit
from apps.core.sms import get_sms_sender

from . import otp, tokens
from .errors import (
    AccountDisabledError,
    InvalidOtpError,
    InvalidPhoneError,
    OtpUnavailableError,
    VerificationUnavailableError,
)
from .models import Device, User
from .phone import PhoneNumberError, normalize_phone

logger = logging.getLogger(__name__)


def _validity_label(ttl_seconds: int) -> str:
    minutes = max(1, -(-ttl_seconds // 60))
    return f"{minutes} minute" + ("s" if minutes > 1 else "")


def otp_sms_text(code: str) -> str:
    return (
        f"Boutik224 : votre code de vérification est {code}. "
        f"Il expire dans {_validity_label(int(settings.OTP_TTL_SECONDS))}. "
        "Ne le partagez avec personne."
    )


def _enforce_quota(key: str, *, limit: int, window_seconds: int) -> None:
    result = hit(key, limit=limit, window_seconds=window_seconds)
    if not result.allowed:
        raise RateLimitedError(retry_after=result.retry_after)


def request_otp(raw_phone: str, client_ip: str) -> None:
    """Génère un code OTP, en stocke le hash et l'envoie par SMS.

    Identique que le numéro corresponde à un compte ou non (connexion comme inscription) : aucune
    lecture de la base. Ordre : quota IP (compte aussi les numéros invalides) -> validation ->
    quota du numéro -> génération et stockage -> envoi. Lève `RateLimitedError`,
    `InvalidPhoneError` ou `OtpUnavailableError`. Le code et le numéro ne sont jamais journalisés.
    """
    try:
        _enforce_quota(
            f"otp:quota:ip:{blind_index(ip_bucket(client_ip))}",
            limit=int(settings.OTP_IP_LIMIT),
            window_seconds=int(settings.OTP_IP_WINDOW_SECONDS),
        )
        try:
            phone = normalize_phone(raw_phone)
        except PhoneNumberError:
            raise InvalidPhoneError() from None
        phone_hash = blind_index(phone)
        _enforce_quota(
            f"otp:quota:phone:{phone_hash}",
            limit=int(settings.OTP_PHONE_LIMIT),
            window_seconds=int(settings.OTP_PHONE_WINDOW_SECONDS),
        )
        code = otp.generate_code()
        otp.store_code(phone_hash, code)
    except redis.RedisError:
        # Échec fermé : sans quotas fiables, on n'envoie pas de SMS (coût, abus).
        logger.error("otp_redis_unavailable")
        raise OtpUnavailableError() from None

    try:
        get_sms_sender().send(phone, otp_sms_text(code))
    except (
        Exception
    ) as exc:  # fournisseur imprévisible : jamais de message ni de trace (texte du SMS)
        logger.error("otp_sms_failed", extra={"error_type": type(exc).__name__})
        _discard_quietly(phone_hash)
        raise OtpUnavailableError() from None


def _discard_quietly(phone_hash: str) -> None:
    try:
        otp.discard_code(phone_hash)
    except redis.RedisError:
        logger.error("otp_discard_failed")


@dataclass(frozen=True)
class LoginResult:
    tokens: tokens.IssuedTokens
    is_new_user: bool


def enforce_verify_quota(client_ip: str) -> None:
    """Quota anti-force-brute par IP de POST /auth/verify/ (compte aussi les requêtes invalides)."""
    try:
        _enforce_quota(
            f"otp:verify:quota:ip:{blind_index(ip_bucket(client_ip))}",
            limit=int(settings.VERIFY_IP_LIMIT),
            window_seconds=int(settings.VERIFY_IP_WINDOW_SECONDS),
        )
    except redis.RedisError:
        logger.error("otp_redis_unavailable")
        raise VerificationUnavailableError() from None


def verify_otp(
    raw_phone: str, code: str, device_id: uuid.UUID, device_name: str = ""
) -> LoginResult:
    """Vérifie le code OTP, crée ou retrouve l'utilisateur et émet les jetons de l'appareil.

    Toute cause d'échec du code (faux, expiré, invalidé, jamais demandé, numéro inconnu) lève la
    même `InvalidOtpError` : la base n'est lue qu'après la preuve du code. Le code est à usage
    unique et les essais sont comptés de façon atomique dans Redis (`otp.consume_attempt`).
    """
    try:
        phone = normalize_phone(raw_phone)
    except PhoneNumberError:
        raise InvalidPhoneError() from None
    try:
        proven = otp.consume_attempt(blind_index(phone), code)
    except redis.RedisError:
        logger.error("otp_redis_unavailable")
        raise VerificationUnavailableError() from None
    if not proven:
        raise InvalidOtpError()
    with transaction.atomic():
        user, created = _get_or_create_user(phone)
        if not user.is_active:
            raise AccountDisabledError()
        if user.phone_verified_at is None:
            user.mark_phone_verified()
        device = _register_device(user, device_id, device_name)
        issued = tokens.issue_tokens(user, device)
        device.refresh_jti = issued.refresh_jti  # remplace (révoque) l'ancien refresh de l'appareil
        device.save(update_fields=["refresh_jti"])
    return LoginResult(tokens=issued, is_new_user=created)


def _get_or_create_user(phone: str) -> tuple[User, bool]:
    phone_hash = blind_index(phone)
    try:
        return User.objects.get(phone_hash=phone_hash), False
    except User.DoesNotExist:
        pass
    try:
        with transaction.atomic():
            return User.objects.create_user(phone), True
    except IntegrityError:  # créé entre-temps par une requête concurrente : contrainte unique
        return User.objects.get(phone_hash=phone_hash), False
    except ValidationError as exc:
        if getattr(exc, "code", None) != "phone_taken":
            raise
        return User.objects.get(phone_hash=phone_hash), False


def _register_device(user: User, device_id: uuid.UUID, name: str) -> Device:
    device, _ = Device.objects.select_for_update().get_or_create(
        user=user, device_id=device_id, defaults={"name": name}
    )
    if name:
        device.name = name
    device.last_seen_at = timezone.now()
    device.revoked_at = None
    device.save(update_fields=["name", "last_seen_at", "revoked_at"])
    return device
