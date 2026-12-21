"""Fournisseurs SMS non réels : mémoire (tests) et fichier local (développement)."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import ClassVar

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from .sms import SmsDeliveryError


@dataclass(frozen=True)
class SentSms:
    to: str
    message: str


class InMemorySmsSender:
    """Faux fournisseur : conserve les messages en mémoire (tests uniquement)."""

    sent: ClassVar[list[SentSms]] = []

    def send(self, to: str, message: str) -> None:
        type(self).sent.append(SentSms(to=to, message=message))

    @classmethod
    def clear(cls) -> None:
        cls.sent.clear()


class DevFileSmsSender:
    """Développement : ajoute chaque SMS (JSON lines) à `settings.SMS_DEV_OUTBOX_FILE`.

    Le texte, donc le code OTP, n'est écrit dans AUCUN log : le développeur lit le fichier (par
    exemple `docker compose exec api tail -n1 /tmp/boutik224-dev-sms.jsonl`). Le fichier est
    créé en 0600, hors du dépôt par défaut (répertoire temporaire), et le fournisseur refuse
    de fonctionner si `DEBUG` est faux : il ne peut pas être activé par erreur en production.
    """

    def send(self, to: str, message: str) -> None:
        if not settings.DEBUG:
            raise ImproperlyConfigured(
                "DevFileSmsSender est réservé au développement (DEBUG=True) : "
                "définir SMS_SENDER avec un fournisseur réel."
            )
        entry = {"sent_at": datetime.now(UTC).isoformat(), "to": to, "message": message}
        flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT
        try:
            fd = os.open(str(settings.SMS_DEV_OUTBOX_FILE), flags, 0o600)
            with os.fdopen(fd, "a", encoding="utf-8") as outbox:
                outbox.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError:
            raise SmsDeliveryError("Boîte d'envoi SMS de développement inaccessible.") from None
