"""Codes du parcours « mon adresse e-mail » (BE-014-a) : publication et envoi par le worker.

Comme pour la connexion, le code et le destinataire ne passent par le broker que chiffrés.
"""

from __future__ import annotations

import json
import logging
import uuid
from dataclasses import asdict, dataclass, field

import redis
from django.conf import settings

from apps.core.crypto import DecryptionError, TokenExpiredError, blind_index, decrypt, encrypt
from apps.core.mailer import send_email
from apps.core.sms_service import send_sms

from . import email_quota, email_texts, metrics, otp, request_quota
from .delivery import DeliveryOutcome, deliver_once
from .email_address import email_lookup_key
from .models import User

logger = logging.getLogger(__name__)

SMS = "sms"
EMAIL = "email"
CONFIRM = "confirm"  # prouver qu'on tient un canal déjà vérifié du compte
LINK = "link"  # prouver qu'on tient la nouvelle adresse


@dataclass(frozen=True)
class AccountCode:
    purpose: str
    channel: str
    user_pk: int
    challenge_id: str = field(repr=False)
    recipient: str = field(repr=False)
    code: str = field(repr=False)
    ip_hash: str = field(repr=False)
    phone_hash: str = field(repr=False)

    def seal(self) -> str:
        return encrypt(json.dumps(asdict(self)))


def scope(user_pk: int, purpose: str) -> str:
    """Espace des codes d'un compte pour une finalité : jamais mêlé aux codes de connexion."""
    return f"account:{user_pk}:{purpose}"


def _open(token: str, *, ttl: int | None = None) -> AccountCode:
    return AccountCode(**json.loads(decrypt(token, ttl=ttl)))


def _is_taken(message: AccountCode) -> bool:
    email_hash = blind_index(email_lookup_key(message.recipient))
    return User.objects.filter(email_hash=email_hash).exclude(pk=message.user_pk).exists()


def _send(message: AccountCode, delivery_id: str) -> None:
    if message.channel == SMS:
        send_sms(
            message.recipient,
            email_texts.confirmation_sms(message.code),
            purpose="email_confirm",
        )
        return
    if not email_quota.allow_account(
        message.recipient, message.ip_hash, delivery_id, link=message.purpose == LINK
    ):
        return
    if message.purpose == CONFIRM:
        subject, text = email_texts.confirmation_email(message.code)
    elif _is_taken(message):
        # La demande ne le dit pas ; la boîte, elle, doit savoir pourquoi aucun code n'arrive.
        subject, text = email_texts.already_linked_email()
    else:
        subject, text = email_texts.verification_email(message.code)
    send_email(message.recipient, subject, text, purpose=f"email_{message.purpose}")


def deliver_account_code(
    delivery_id: str, token: str, *, redelivered: bool = False
) -> DeliveryOutcome:
    try:
        uuid.UUID(delivery_id)
        message = _open(token, ttl=int(settings.OTP_TTL_SECONDS))
    except TokenExpiredError:
        return DeliveryOutcome.STALE
    except (ValueError, TypeError, DecryptionError):
        return DeliveryOutcome.INVALID
    return deliver_once(
        delivery_id,
        redelivered=redelivered,
        is_pending=lambda: otp.is_pending(
            scope(message.user_pk, message.purpose), message.challenge_id
        ),
        send=lambda: _send(message, delivery_id),
    )


def abandon_account_code(token: str, *, error_type: str) -> None:
    """Dernier essai raté : le code est supprimé ; un code de confirmation, compté sur les quotas
    du numéro, est rendu à la journée."""
    logger.error("account_code_failed", extra={"error_type": error_type})
    try:
        message = _open(token)
    except (ValueError, TypeError, DecryptionError):
        logger.error("otp_discard_failed")
        return
    (metrics.OTP_SMS_FAILED if message.channel == SMS else metrics.OTP_EMAIL_FAILED).inc()
    try:
        otp.discard_sms_code(scope(message.user_pk, message.purpose), message.challenge_id)
        if message.purpose == CONFIRM:
            request_quota.refund_day(message.phone_hash, message.ip_hash, message.challenge_id)
    except redis.RedisError:
        logger.error("otp_discard_failed")
