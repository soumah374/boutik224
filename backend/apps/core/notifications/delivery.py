"""Envoi d'une notification : push d'abord, SMS seulement si le modèle l'autorise.

Aucune transaction n'est ouverte pendant un appel réseau. Une notification est prise par un
bail (`sending`) : un message livré deux fois n'envoie rien de plus. Le canal SMS est enregistré
AVANT l'appel : un envoi interrompu n'est jamais refait (chaque SMS coûte).
"""

from __future__ import annotations

import logging
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone

from apps.accounts import selectors as account_selectors
from apps.core.sms import SmsDeliveryError
from apps.core.sms_service import send_sms

from . import fcm, selectors, templates
from .models import DeviceToken, Notification
from .sms_quota import allow_balance_sms

logger = logging.getLogger(__name__)

# Au-delà du pire cas réseau : passé ce délai, l'envoi est considéré interrompu.
LEASE = timedelta(minutes=5)
State = Notification.State
Channel = Notification.Channel


def deliver(notification_id: int) -> int | None:
    """Un essai d'envoi. Renvoie le délai (secondes) avant le suivant s'il en faut un."""
    row = _claim(notification_id)
    if row is None:
        return None
    template = templates.TEMPLATES.get(row.template)
    if template is None:
        return _finish(row, State.FAILED, reason="unknown_template")
    recipient = account_selectors.notification_recipient(row.user_id)
    if recipient is None:
        return _finish(row, State.SKIPPED, reason="no_account")
    if template.category == templates.MARKETING and not recipient.marketing_consent:
        return _finish(row, State.SKIPPED, reason="no_consent")

    body = template.body(row.context)
    tokens = selectors.usable_tokens(row.user_id)
    pushed = fcm.is_configured()
    if pushed and tokens:
        outcomes = _push(row, tokens, template.title, body)
        if fcm.Outcome.SENT in outcomes:
            return _finish(row, State.SENT, channel=Channel.PUSH)
        if (
            fcm.Outcome.UNAVAILABLE in outcomes
            and row.attempts < settings.NOTIFICATION_MAX_ATTEMPTS
        ):
            return _retry(row)

    if template.sms_allowed:
        return _send_sms(row, template, body)
    if not tokens:
        return _finish(row, State.SKIPPED, reason="no_push_token")
    if not pushed:
        return _finish(row, State.SKIPPED, reason="push_disabled")
    return _finish(row, State.FAILED, reason="push_failed")


def _push(row: Notification, tokens: list[DeviceToken], title: str, body: str) -> set[fcm.Outcome]:
    outcomes = set()
    for device in tokens:
        outcome = fcm.send(
            device.token,
            title=title,
            body=body,
            data={"template": row.template},
            key=f"notification-{row.pk}",
        )
        outcomes.add(outcome)
        if outcome is fcm.Outcome.INVALID_TOKEN:
            # Un jeton renouvelé entre-temps est une autre ligne : il n'est pas perdu.
            DeviceToken.objects.filter(pk=device.pk).delete()
    return outcomes


def _send_sms(row: Notification, template: templates.Template, body: str) -> int | None:
    # Relu juste avant l'envoi : compte et consentement ont pu changer pendant le push.
    recipient = account_selectors.notification_recipient(row.user_id)
    if recipient is None or (
        template.category == templates.MARKETING and not recipient.marketing_consent
    ):
        return _finish(row, State.SKIPPED, reason="no_consent" if recipient else "no_account")
    if template.sms_daily and not allow_balance_sms(recipient.phone):
        return _finish(row, State.SKIPPED, reason="sms_quota")
    if not _held(row).update(channel=Channel.SMS):
        return None  # bail perdu : un autre traitement a repris la ligne
    try:
        send_sms(recipient.phone, templates.sms_text(body), purpose="notification")
    except SmsDeliveryError:
        return _finish(row, State.FAILED, channel=Channel.SMS, reason="sms_failed")
    return _finish(row, State.SENT, channel=Channel.SMS)


def _claim(notification_id: int) -> Notification | None:
    now = timezone.now()
    with transaction.atomic():
        row = (
            Notification.objects.select_for_update(skip_locked=True)
            .filter(pk=notification_id, state=State.PENDING, next_attempt_at__lte=now)
            .first()
        )
        if row is None:
            return None
        row.transition_to(State.SENDING)
        row.attempts += 1
        row.next_attempt_at = now + LEASE
        row.channel = ""
        row.save(update_fields=["state", "attempts", "next_attempt_at", "channel"])
    return row


def _held(row: Notification) -> QuerySet[Notification]:
    """La ligne, tant que le bail de cet essai tient."""
    return Notification.objects.filter(pk=row.pk, state=State.SENDING, attempts=row.attempts)


def _finish(row: Notification, state: str, *, channel: str = "", reason: str = "") -> int | None:
    """État final ; renvoie None : aucun nouvel essai."""
    row.transition_to(state)
    _held(row).update(
        state=state, channel=channel, reason=reason, context={}, finished_at=timezone.now()
    )
    logger.info(
        "notification_finished",
        extra={"notification_id": row.pk, "outcome": state, "channel": channel, "reason": reason},
    )
    return None


def _retry(row: Notification) -> int:
    delay = int(settings.NOTIFICATION_RETRY_DELAY) * 2 ** (row.attempts - 1)
    row.transition_to(State.PENDING)
    _held(row).update(
        state=State.PENDING, next_attempt_at=timezone.now() + timedelta(seconds=delay)
    )
    return delay
