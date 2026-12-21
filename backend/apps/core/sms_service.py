"""Squelette (rouge) : envoi journalisé."""

from __future__ import annotations

from .models import SmsLog
from .sms import SmsSendResult, get_sms_provider


def send_sms(to: str, text: str, *, purpose: str) -> SmsSendResult:
    return get_sms_provider().send(to, text, purpose=purpose)


def refresh_sms_status(log: SmsLog) -> str:
    return log.status


def refresh_pending_statuses(limit: int = 100) -> int:
    return 0
