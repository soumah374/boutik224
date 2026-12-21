"""Services du module accounts."""

from __future__ import annotations

import logging

import redis
from django.conf import settings

from apps.core.client_ip import ip_bucket
from apps.core.crypto import blind_index
from apps.core.exceptions import RateLimitedError
from apps.core.rate_limit import hit
from apps.core.sms import get_sms_sender

from . import otp
from .errors import InvalidPhoneError, OtpUnavailableError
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
