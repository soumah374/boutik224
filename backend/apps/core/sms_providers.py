"""Fournisseurs SMS non réels : mémoire (tests) et fichier local (développement)."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import ClassVar

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from .sms import SmsPermanentError, SmsSendResult, SmsStatus, SmsTemporaryError


@dataclass(frozen=True)
class SentSms:
    to: str
    message: str
    purpose: str = ""


class InMemorySmsSender:
    """Faux fournisseur : conserve les messages en mémoire (tests uniquement).

    `failure` : exception à lever à l'envoi (simule une panne) ; `statuses` : statut renvoyé par
    `status()` par identifiant (défaut : delivered).
    """

    name = "memory"
    sent: ClassVar[list[SentSms]] = []
    statuses: ClassVar[dict[str, SmsStatus]] = {}
    failure: ClassVar[SmsTemporaryError | SmsPermanentError | None] = None

    def send(self, to: str, text: str, *, purpose: str) -> SmsSendResult:
        failure = type(self).failure
        if failure is not None:
            raise failure
        type(self).sent.append(SentSms(to=to, message=text, purpose=purpose))
        return SmsSendResult(
            provider=self.name, provider_message_id=f"mem-{len(self.sent)}", status=SmsStatus.QUEUED
        )

    def status(self, provider_message_id: str) -> SmsStatus:
        return type(self).statuses.get(provider_message_id, SmsStatus.DELIVERED)

    @classmethod
    def clear(cls) -> None:
        cls.sent.clear()
        cls.statuses.clear()
        cls.failure = None


class DevFileSmsSender:
    """Développement : ajoute chaque SMS (JSON lines) à `settings.SMS_DEV_OUTBOX_FILE`.

    Le texte, donc le code OTP, n'est écrit dans AUCUN log : le développeur lit le fichier (par
    exemple `docker compose exec api tail -n1 /tmp/boutik224-dev-sms.jsonl`). Le fichier est
    créé en 0600, hors du dépôt par défaut (répertoire temporaire), et le fournisseur refuse
    de fonctionner si `DEBUG` est faux : il ne peut pas être activé par erreur en production.
    """

    name = "dev_file"

    def send(self, to: str, text: str, *, purpose: str) -> SmsSendResult:
        if not settings.DEBUG:
            raise ImproperlyConfigured(
                "DevFileSmsSender est réservé au développement (DEBUG=True) : "
                "définir SMS_PROVIDERS avec un fournisseur réel."
            )
        entry = {
            "sent_at": datetime.now(UTC).isoformat(),
            "to": to,
            "purpose": purpose,
            "message": text,
        }
        flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT
        try:
            fd = os.open(str(settings.SMS_DEV_OUTBOX_FILE), flags, 0o600)
            with os.fdopen(fd, "a", encoding="utf-8") as outbox:
                outbox.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError:
            raise SmsPermanentError(
                "Boîte d'envoi SMS de développement inaccessible.", error_type="dev_outbox"
            ) from None
        return SmsSendResult(
            provider=self.name, provider_message_id="dev-file", status=SmsStatus.SENT
        )

    def status(self, provider_message_id: str) -> SmsStatus:
        return SmsStatus.SENT
