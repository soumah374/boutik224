"""Adresse e-mail d'un compte (BE-014-a) : ajouter, vérifier, changer, retirer.

Une session ne suffit pas : ajouter ou changer commence par un code reçu au NUMÉRO du compte ;
l'adresse actuelle ne peut confirmer que son propre retrait. La nouvelle adresse n'est écrite en
base qu'après son propre code ; en attendant, elle n'existe que chiffrée dans Redis et l'ancienne
reste active. Titulaire qui n'a plus son numéro : c'est le changement de numéro (BE-074).
"""

from __future__ import annotations

import logging

import redis
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.core.crypto import blind_index, decrypt, encrypt
from apps.core.mailer import email_is_enabled
from apps.core.outbox import publish_event
from apps.core.sms import sms_is_configured

from . import email_texts, otp, request_quota, selectors, services
from .code_delivery import CONFIRM, EMAIL, LINK, SMS, AccountCode, scope
from .email_address import EmailAddressError, email_lookup_key, mask_email, normalize_email
from .errors import (
    EmailChannelDisabledError,
    EmailNotAllowedError,
    EmailNotSetError,
    InvalidCodeError,
    InvalidEmailError,
    InvalidTokenError,
    OtpUnavailableError,
    PhoneNotVerifiedError,
    SmsConfirmationRequiredError,
    VerificationUnavailableError,
)
from .events import EMAIL_CHANGED
from .models import EmailChange, User

logger = logging.getLogger(__name__)


def request_confirmation(user: User, client_ip: str, channel: str = SMS) -> str:
    """Envoie un code au numéro (ou à l'adresse actuelle) ; rend l'identifiant de la demande.

    Compte sur les mêmes quotas que les demandes de connexion du numéro.
    """
    services.enforce_code_ip_quota(client_ip)
    if channel == EMAIL:
        if services.is_staff_account(user):
            raise EmailNotAllowedError()
        if not email_is_enabled():
            raise EmailChannelDisabledError()
        if not user.email or user.email_verified_at is None:
            raise EmailNotSetError()
        recipient = user.email
    else:
        if not user.phone or not user.is_phone_verified:
            raise PhoneNotVerifiedError()
        if not sms_is_configured():
            raise OtpUnavailableError()
        recipient = user.phone
    try:
        address = services.enforce_number_quotas(user.phone_hash, client_ip)
    except redis.RedisError:
        logger.error("otp_redis_unavailable")
        raise OtpUnavailableError() from None
    return _issue(user, CONFIRM, channel, recipient, address, channel=channel)


def _issue(
    user: User,
    purpose: str,
    sent_by: str,
    recipient: str,
    ip_hash: str,
    **stored: str,
) -> str:
    """Enregistre un code pour ce compte et cette finalité, puis le publie."""
    codes = scope(user.pk, purpose)
    code, challenge_id = otp.generate_code(), otp.new_challenge_id()
    try:
        otp.store_sms_code(codes, challenge_id, code)
        for name, value in stored.items():
            otp.attach(codes, challenge_id, name, value)
    except redis.RedisError:
        logger.error("otp_redis_unavailable")
        raise OtpUnavailableError() from None
    message = AccountCode(
        purpose=purpose,
        channel=sent_by,
        user_pk=user.pk,
        challenge_id=challenge_id,
        recipient=recipient,
        code=code,
        ip_hash=ip_hash,
        phone_hash=user.phone_hash,
    )
    from . import tasks  # import différé : tasks importe ce module

    try:
        task = tasks.send_account_email if sent_by == EMAIL else tasks.send_account_code
        services.publish_delivery(task, message.seal())
    except Exception as exc:
        services.report_enqueue_failure(exc)
        services.discard_quietly(codes, challenge_id)
        raise OtpUnavailableError() from None
    return challenge_id


def _consume(codes: str, challenge_id: str, code: str) -> None:
    try:
        matched = otp.consume_sms_code(codes, challenge_id, code)
    except redis.RedisError:
        logger.error("otp_redis_unavailable")
        raise VerificationUnavailableError() from None
    if not matched:
        raise InvalidCodeError()


def _pending_value(codes: str, challenge_id: str, name: str) -> str | None:
    try:
        return otp.read(codes, challenge_id, name)
    except redis.RedisError:
        logger.error("otp_redis_unavailable")
        raise VerificationUnavailableError() from None


def start_link(user: User, raw_email: str, *, challenge_id: str, code: str, client_ip: str) -> str:
    """Code de confirmation prouvé : envoie un code à la nouvelle adresse.

    Même réponse que l'adresse soit libre ou déjà liée à un autre compte.
    """
    try:
        email = normalize_email(raw_email)
    except EmailAddressError:
        raise InvalidEmailError() from None
    if services.is_staff_account(user):
        raise EmailNotAllowedError()
    if not email_is_enabled():
        raise EmailChannelDisabledError()
    proof = scope(user.pk, CONFIRM)
    # Refusé avant d'être essayé : le code reste utilisable pour retirer l'adresse.
    if _pending_value(proof, challenge_id, "channel") == EMAIL:
        raise SmsConfirmationRequiredError()
    _consume(proof, challenge_id, code)
    return _issue(
        user,
        LINK,
        EMAIL,
        email,
        request_quota.address_hash(client_ip),
        email=encrypt(email),
    )


def confirm_link(user: User, device_pk: int, *, challenge_id: str, code: str) -> str:
    """Code reçu à la nouvelle adresse : elle remplace l'ancienne. Rend l'adresse masquée.

    Une adresse liée entre-temps à un autre compte est refusée comme un code faux.
    """
    codes = scope(user.pk, LINK)
    pending = _pending_value(codes, challenge_id, "email")
    _consume(codes, challenge_id, code)
    if not pending:
        raise InvalidCodeError()
    email = decrypt(pending)
    with transaction.atomic():
        account = _locked(user, device_pk)
        if services.is_staff_account(account):
            raise EmailNotAllowedError()
        previous = account.email
        account.email = email
        account.email_hash = blind_index(email_lookup_key(email))
        account.email_verified_at = timezone.now()
        try:
            with transaction.atomic():
                account.save(update_fields=["email", "email_hash", "email_verified_at"])
        except IntegrityError:
            raise InvalidCodeError() from None
        kind = email_texts.CHANGED if previous else email_texts.ADDED
        _record_change(account, kind, previous)
    _forget_codes(user.pk)
    return str(mask_email(email))


def remove_email(user: User, device_pk: int, *, challenge_id: str, code: str) -> None:
    """Retire l'adresse, après un code de confirmation. Sans adresse : rien à faire."""
    _consume(scope(user.pk, CONFIRM), challenge_id, code)
    with transaction.atomic():
        account = _locked(user, device_pk)
        previous = account.email
        if not previous:
            return
        account.email = account.email_hash = account.email_verified_at = None
        account.save(update_fields=["email", "email_hash", "email_verified_at"])
        _record_change(account, email_texts.REMOVED, previous)
    _forget_codes(user.pk)


def _locked(user: User, device_pk: int) -> User:
    """Compte verrouillé ; ni suspension, ni suppression, ni déconnexion ne passent avant la fin."""
    if not selectors.lock_live_session(user.pk, device_pk):
        raise InvalidTokenError()
    return User.objects.get(pk=user.pk)


def _record_change(account: User, kind: str, previous: str | None) -> None:
    notice = EmailChange.objects.create(user=account, kind=kind, previous_email=previous)
    publish_event(EMAIL_CHANGED, {"version": 1, "notice_id": notice.pk})


def _forget_codes(user_pk: int) -> None:
    """Codes en attente du compte (au mieux : ils expirent seuls)."""
    try:
        for purpose in (CONFIRM, LINK):
            otp.discard_all(scope(user_pk, purpose))
    except redis.RedisError:
        logger.error("otp_discard_failed")
