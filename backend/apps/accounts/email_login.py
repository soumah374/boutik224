"""Code de connexion par e-mail (BE-014-a).

La requête HTTP ne lit jamais le compte : pour `email` ou `both`, elle publie UNE tâche de
routage, la même que le numéro ait un compte ou non. C'est le worker qui choisit :

- quotas de l'appelant non atteints (comptés dans la requête, avant toute lecture du compte),
  compte public actif, numéro vérifié, adresse vérifiée, canal ouvert, quota de la boîte non
  atteint : e-mail (et SMS si `both`) ;
- sinon : SMS, sans rien dire.

Le code envoyé par e-mail est lié à l'empreinte de l'adresse : il ne vaut que tant que le compte
garde cette adresse, et ne crée jamais de compte ni ne vérifie un numéro (`services.verify_otp`).
"""

from __future__ import annotations

import json
import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field

import redis
from django.conf import settings

from apps.core.crypto import DecryptionError, TokenExpiredError, blind_index, decrypt, encrypt
from apps.core.mailer import email_is_enabled, send_email
from apps.core.sms import sms_is_configured

from . import email_quota, email_texts, metrics, otp, services
from .delivery import DeliveryOutcome, deliver_once
from .models import User

logger = logging.getLogger(__name__)

SMS, EMAIL, BOTH = "sms", "email", "both"


@dataclass(frozen=True)
class LoginCode:
    """Contenu chiffré des messages de la file."""

    phone: str = field(repr=False)
    code: str = field(repr=False)
    challenge_id: str = field(repr=False)
    ip_hash: str = field(repr=False)
    channel: str
    mail_allowed: bool = False  # verdict des quotas de l'appelant, rendu avant la lecture du compte
    email: str | None = field(default=None, repr=False)

    @property
    def phone_hash(self) -> str:
        return blind_index(self.phone)

    def seal(self, email: str | None = None, *, keep: bool = False) -> str:
        """`keep` : si l'envoi échoue, ni le code n'est supprimé ni la demande rendue."""
        data: dict[str, str | bool] = {
            "p": self.phone,
            "c": self.code,
            "r": self.challenge_id,
            "a": self.ip_hash,
            "ch": self.channel,
            "m": self.mail_allowed,
        }
        if email is not None:
            data["e"] = email
        if keep:
            data["k"] = True
        return encrypt(json.dumps(data))

    @classmethod
    def open(cls, token: str, *, ttl: int | None = None) -> LoginCode:
        data = json.loads(decrypt(token, ttl=ttl))
        return cls(
            phone=str(data["p"]),
            code=str(data["c"]),
            challenge_id=str(data["r"]),
            ip_hash=str(data["a"]),
            channel=str(data["ch"]),
            mail_allowed=data.get("m") is True,
            email=data.get("e"),
        )


def publish_dispatch(message: LoginCode) -> None:
    from . import tasks  # import différé : tasks importe ce module

    # Un routage abandonné ne rend rien : il échoue après la lecture du compte.
    services.publish_delivery(tasks.dispatch_otp, message.seal(keep=True))


def _publish(task_name: str, delivery_id: str, token: str) -> None:
    """Sous-envoi d'un message de la file : identifiant dérivé, donc envoyé une seule fois."""
    from . import tasks

    getattr(tasks, task_name).apply_async(
        args=[str(uuid.uuid5(uuid.UUID(delivery_id), task_name)), token],
        expires=int(settings.OTP_TTL_SECONDS),
    )


def _email_account(phone_hash: str) -> User | None:
    """Le compte qui peut recevoir son code par e-mail, ou None."""
    user = User.objects.filter(
        phone_hash=phone_hash,
        is_active=True,
        anonymized_at__isnull=True,
        phone_verified_at__isnull=False,
        email_hash__isnull=False,
    ).first()
    return None if user is None or services.is_staff_account(user) else user


def _route(message: LoginCode, delivery_id: str) -> None:
    user = None
    if message.mail_allowed and email_is_enabled():
        user = _email_account(message.phone_hash)
    emailed = False
    if (
        user is not None
        and user.email
        and user.email_hash
        and email_quota.allow_box(user.email, message.ip_hash, delivery_id)
    ):
        # Lié avant l'envoi : le code n'est saisissable qu'une fois reçu.
        otp.attach(message.phone_hash, message.challenge_id, "email", user.email_hash)
        _publish("send_otp_email", delivery_id, message.seal(email=user.email))
        emailed = True
    if (message.channel == BOTH or not emailed) and sms_is_configured():
        # Même sort en cas d'échec, que le compte ait une adresse ou non : sinon les quotas
        # restants diraient qui reçoit par e-mail.
        _publish("send_otp_sms", delivery_id, message.seal(keep=True))


def _deliver(
    delivery_id: str,
    token: str,
    redelivered: bool,
    send_message: Callable[[LoginCode, str], None],
) -> DeliveryOutcome:
    try:
        uuid.UUID(delivery_id)
        message = LoginCode.open(token, ttl=int(settings.OTP_TTL_SECONDS))
    except TokenExpiredError:
        return DeliveryOutcome.STALE
    except (ValueError, KeyError, TypeError, DecryptionError):
        return DeliveryOutcome.INVALID
    return deliver_once(
        delivery_id,
        redelivered=redelivered,
        is_pending=lambda: otp.is_pending(message.phone_hash, message.challenge_id),
        send=lambda: send_message(message, delivery_id),
    )


def dispatch(delivery_id: str, token: str, *, redelivered: bool = False) -> DeliveryOutcome:
    return _deliver(delivery_id, token, redelivered, _route)


def _send_email(message: LoginCode, delivery_id: str) -> None:
    subject, text = email_texts.login_email(message.code)
    send_email(str(message.email), subject, text, purpose="otp")


def deliver_otp_email(
    delivery_id: str, token: str, *, redelivered: bool = False
) -> DeliveryOutcome:
    return _deliver(delivery_id, token, redelivered, _send_email)


def abandon_otp_email(token: str, *, error_type: str) -> None:
    """E-mail abandonné : s'il était le seul canal, le même code part par SMS."""
    metrics.OTP_EMAIL_FAILED.inc()
    logger.error("otp_email_failed", extra={"error_type": error_type})
    try:
        message = LoginCode.open(token)
        if message.channel == EMAIL and sms_is_configured():
            fallback_of = str(uuid.uuid5(uuid.NAMESPACE_OID, message.challenge_id))
            _publish("send_otp_sms", fallback_of, message.seal(keep=True))
    except (ValueError, KeyError, TypeError, DecryptionError, redis.RedisError, OSError) as exc:
        logger.error("otp_fallback_failed", extra={"error_type": type(exc).__name__})
