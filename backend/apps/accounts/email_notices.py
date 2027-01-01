"""Le titulaire est prévenu de tout changement d'adresse (BE-014-a), après la transaction, par
l'outbox : par SMS à son numéro, et à l'ancienne adresse quand il y en avait une."""

from __future__ import annotations

import logging

from apps.core.mailer import EmailPermanentError, email_is_enabled, send_email
from apps.core.sms import SmsPermanentError, sms_is_configured
from apps.core.sms_service import send_sms

from . import email_texts
from .models import EmailChange

logger = logging.getLogger(__name__)


def notify_phone(notice_id: int) -> None:
    notice = EmailChange.objects.select_related("user").filter(pk=notice_id).first()
    if notice is None or not notice.user.phone or not sms_is_configured():
        return
    try:
        send_sms(notice.user.phone, email_texts.change_sms(notice.kind), purpose="email_change")
    except SmsPermanentError:
        logger.error("email_change_sms_refused")


def notify_previous_address(notice_id: int) -> None:
    """L'ancienne adresse n'est gardée que jusqu'à cet envoi."""
    notice = EmailChange.objects.filter(pk=notice_id).first()
    if notice is None or not notice.previous_email:
        return
    if email_is_enabled():
        subject, text = email_texts.change_email(notice.kind)
        try:
            send_email(notice.previous_email, subject, text, purpose="email_notice")
        except EmailPermanentError:
            logger.error("email_change_notice_refused")
    notice.previous_email = None
    notice.save(update_fields=["previous_email"])
