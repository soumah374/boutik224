"""Port d'envoi de SMS. L'implémentation est choisie par `settings.SMS_SENDER`.

Aucun fournisseur réel dans le code applicatif pour l'instant : `InMemorySmsSender` (tests) et
`DevFileSmsSender` (développement), voir `apps/core/sms_providers.py`. Un adaptateur réel
(Orange, MTN…) implémentera `SmsSender` et lèvera `SmsDeliveryError` en cas d'échec ; son
message ne doit contenir NI le texte du SMS NI le numéro.
"""

from __future__ import annotations

from typing import Protocol

from django.conf import settings
from django.utils.module_loading import import_string


class SmsDeliveryError(Exception):
    """Le fournisseur n'a pas accepté le message (réseau, quota, refus)."""


class SmsSender(Protocol):
    def send(self, to: str, message: str) -> None:
        """Envoie `message` au numéro E.164 `to`. Lève `SmsDeliveryError` en cas d'échec."""
        ...


def get_sms_sender() -> SmsSender:
    sender: SmsSender = import_string(settings.SMS_SENDER)()
    return sender
