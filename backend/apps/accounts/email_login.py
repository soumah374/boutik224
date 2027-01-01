"""Code de connexion par e-mail (BE-014-a).

La requête HTTP ne lit jamais le compte. Pour `email` ou `both`, que le numéro ait un compte ou
non, elle publie les deux mêmes tâches :

- `otp_slot`, sur la file `otp` : lit le compte, confie l'envoi à un fil d'exécution à part, puis
  garde son exécutant une durée FIXE (`OTP_SLOT_MS`). Ni la durée d'un envoi, ni ses échecs, ni
  ses nouveaux essais ne changent ce temps : il ne dit rien du numéro demandé.
- `otp_fallback_check`, sur `default`, après `OTP_EMAIL_FALLBACK_SECONDS` : si rien n'est parti
  (worker `otp` arrêté ou en retard, fil perdu, envoi trop long), le code part par SMS.

L'e-mail part seulement si les quotas de l'appelant passaient (comptés dans la requête), pour un
compte public actif, numéro et adresse vérifiés, canal ouvert et quota de la boîte non atteint ;
sinon c'est le SMS, sans rien dire. Le code envoyé par e-mail est lié à l'empreinte de l'adresse :
il ne vaut que tant que le compte garde cette adresse, et ne crée jamais de compte ni ne vérifie un
numéro (`services.verify_otp`).
"""

from __future__ import annotations

import json
import logging
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field

from django.conf import settings
from django.db import connections

from apps.core.crypto import DecryptionError, TokenExpiredError, blind_index, decrypt, encrypt
from apps.core.mailer import EmailPermanentError, email_is_enabled, send_email
from apps.core.otp_dev_log import log_otp_code
from apps.core.redis_client import get_redis
from apps.core.sms import SmsPermanentError, sms_is_configured
from apps.core.sms_service import send_sms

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

    @property
    def phone_hash(self) -> str:
        return blind_index(self.phone)

    def seal(self) -> str:
        return encrypt(
            json.dumps(
                {
                    "p": self.phone,
                    "c": self.code,
                    "r": self.challenge_id,
                    "a": self.ip_hash,
                    "ch": self.channel,
                    "m": self.mail_allowed,
                }
            )
        )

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
        )


def publish(message: LoginCode) -> None:
    """Les deux mêmes publications pour tout numéro."""
    from . import tasks  # import différé : tasks importe ce module

    token = message.seal()
    services.publish_delivery(tasks.otp_slot, token)
    try:
        services.publish_delivery(
            tasks.otp_fallback_check, token, countdown=int(settings.OTP_EMAIL_FALLBACK_SECONDS)
        )
    except Exception as exc:  # l'envoi est publié : le code ne doit pas être supprimé
        services.report_enqueue_failure(exc)


# ------------------------------------------------------------------ ce qui est déjà parti


def _marker(message: LoginCode, channel: str) -> str:
    return f"otp:sent:{channel}:{message.challenge_id}"


def _was_sent(message: LoginCode, channel: str) -> bool:
    return bool(get_redis().exists(_marker(message, channel)))


def _attempt(message: LoginCode, channel: str, send: Callable[[], None]) -> bool:
    """Envoie, avec les essais bornés par `OTP_SMS_MAX_ATTEMPTS`. Faux : échec définitif ; vrai :
    parti, ou plus rien à envoyer (code utilisé, déjà parti, repli par SMS déjà fait)."""
    attempts = int(settings.OTP_SMS_MAX_ATTEMPTS)
    for attempt in range(1, attempts + 1):
        replaced = channel == EMAIL and message.channel == EMAIL and _was_sent(message, SMS)
        if replaced or _was_sent(message, channel):
            return True
        if not otp.is_pending(message.phone_hash, message.challenge_id):
            return True
        try:
            send()
        except (SmsPermanentError, EmailPermanentError):
            return False
        except Exception as exc:
            if attempt == attempts:
                return False
            logger.warning(
                "otp_send_retry", extra={"attempt": attempt, "error_type": type(exc).__name__}
            )
            time.sleep(float(settings.OTP_SMS_RETRY_DELAY) * 2 ** (attempt - 1))
        else:
            get_redis().set(_marker(message, channel), 1, ex=int(settings.OTP_TTL_SECONDS))
            return True
    return False


def _send_sms(message: LoginCode) -> None:
    if not sms_is_configured():
        return

    def send() -> None:
        log_otp_code(message.phone, message.code)  # développement local uniquement
        send_sms(message.phone, services.otp_sms_text(message.code), purpose="otp")

    if not _attempt(message, SMS, send):
        metrics.OTP_SMS_FAILED.inc()
        logger.error("otp_sms_failed")


def _send_all(message: LoginCode, email: str | None, with_sms: bool) -> None:
    if with_sms:
        _send_sms(message)
    if email is None:
        return
    subject, text = email_texts.login_email(message.code)
    if not _attempt(message, EMAIL, lambda: send_email(email, subject, text, purpose="otp")):
        metrics.OTP_EMAIL_FAILED.inc()
        logger.error("otp_email_failed")
        if message.channel == EMAIL:
            _send_sms(message)


def _spawn(work: Callable[[], None]) -> threading.Thread | None:
    """Exécute l'envoi hors du temps de la tâche. `OTP_SLOT_MS` à 0 (tests) : sur place."""

    def guarded() -> None:
        try:
            work()
        except Exception as exc:  # rien à relancer : le contrôle programmé couvre
            logger.error("otp_send_failed", extra={"error_type": type(exc).__name__})

    if int(settings.OTP_SLOT_MS) <= 0:
        guarded()
        return None

    def run() -> None:
        try:
            guarded()
        finally:
            connections.close_all()  # les connexions de ce fil seulement

    thread = threading.Thread(target=run, name="otp-send")
    thread.start()
    return thread


# ------------------------------------------------------------------ les deux tâches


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
    sms_already = _was_sent(message, SMS)
    replaced = message.channel == EMAIL and sms_already
    user = None
    if message.mail_allowed and email_is_enabled() and not replaced:
        user = _email_account(message.phone_hash)
    email = None
    if (
        user is not None
        and user.email
        and user.email_hash
        and email_quota.allow_box(user.email, message.ip_hash, delivery_id)
    ):
        # Lié avant l'envoi : le code n'est saisissable qu'une fois reçu.
        otp.attach(message.phone_hash, message.challenge_id, "email", user.email_hash)
        email = user.email
    with_sms = (message.channel == BOTH or email is None) and not sms_already
    # Toujours un fil, même sans rien à envoyer : le même travail pour tout numéro.
    _spawn(lambda: _send_all(message, email, with_sms))


def _check(message: LoginCode, delivery_id: str) -> None:
    if _was_sent(message, SMS) or _was_sent(message, EMAIL) or not sms_is_configured():
        return
    metrics.OTP_FALLBACK.inc()
    logger.warning("otp_fallback_sms")
    _spawn(lambda: _send_sms(message))


def _handle(
    delivery_id: str,
    token: str,
    redelivered: bool,
    work: Callable[[LoginCode, str], None],
) -> DeliveryOutcome:
    try:
        uuid.UUID(delivery_id)
        message = LoginCode.open(token, ttl=int(settings.OTP_TTL_SECONDS))
    except TokenExpiredError:
        return DeliveryOutcome.STALE
    except (ValueError, KeyError, TypeError, DecryptionError):
        return DeliveryOutcome.INVALID
    try:
        return deliver_once(
            delivery_id,
            redelivered=redelivered,
            is_pending=lambda: otp.is_pending(message.phone_hash, message.challenge_id),
            send=lambda: work(message, delivery_id),
        )
    except Exception as exc:  # jamais de nouvel essai en file : il dépendrait du numéro
        logger.error("otp_slot_failed", extra={"error_type": type(exc).__name__})
        return DeliveryOutcome.ABANDONED


def run_slot(delivery_id: str, token: str, *, redelivered: bool = False) -> DeliveryOutcome:
    deadline = time.monotonic() + int(settings.OTP_SLOT_MS) / 1000
    try:
        return _handle(delivery_id, token, redelivered, _route)
    finally:
        remaining = deadline - time.monotonic()
        if remaining > 0:
            time.sleep(remaining)


def run_check(delivery_id: str, token: str, *, redelivered: bool = False) -> DeliveryOutcome:
    return _handle(delivery_id, token, redelivered, _check)
