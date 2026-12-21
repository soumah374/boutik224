"""Squelette (rouge) : fournisseur composite."""

from __future__ import annotations

from collections.abc import Sequence

from .sms import SmsProvider, SmsSendResult, SmsStatus


class FailoverSmsProvider:
    name = "failover"

    def __init__(self, providers: Sequence[SmsProvider], **options: object) -> None:
        self.providers = list(providers)

    def send(self, to: str, text: str, *, purpose: str) -> SmsSendResult:
        return self.providers[0].send(to, text, purpose=purpose)

    def status(self, provider_message_id: str) -> SmsStatus:
        return SmsStatus.UNKNOWN
