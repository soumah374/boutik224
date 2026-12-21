"""Squelette (rouge) des adaptateurs HTTP."""

from __future__ import annotations

from .sms import SmsSendResult, SmsStatus


class _Skeleton:
    name = ""

    def send(self, to: str, text: str, *, purpose: str) -> SmsSendResult:
        return SmsSendResult(provider=self.name, provider_message_id="", status=SmsStatus.UNKNOWN)

    def status(self, provider_message_id: str) -> SmsStatus:
        return SmsStatus.UNKNOWN


class AggregatorSmsProvider(_Skeleton):
    name = "aggregator"


class OperatorSmsProvider(_Skeleton):
    name = "operator"
