"""Interface des fournisseurs SMS (BE-014), qui fait évoluer le port `SmsSender` de BE-011.

- `SmsProvider` : `send(to, text, *, purpose)` -> `SmsSendResult`, `status(id)` -> `SmsStatus`.
- Erreurs typées : `SmsTemporaryError` (5xx, délai dépassé, réseau : on bascule sur le fournisseur
  suivant) et `SmsPermanentError` (refus définitif : pas de bascule). `SmsAllProvidersFailedError`
  quand tous les fournisseurs ont échoué.
- Les fournisseurs sont désignés par des alias (`settings.SMS_PROVIDERS`, ordre = priorité) ;
  `get_sms_provider()` renvoie le fournisseur composite à bascule automatique.

Aucun message d'exception ne doit contenir le texte du SMS, le code OTP, le numéro ni une clé.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import Protocol

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.utils.module_loading import import_string

# Alias -> classe. Les deux premiers sont les seuls autorisés en production.
PROVIDER_CLASSES: dict[str, str] = {
    "aggregator": "apps.core.sms_adapters.AggregatorSmsProvider",
    "operator": "apps.core.sms_adapters.OperatorSmsProvider",
    "dev_file": "apps.core.sms_providers.DevFileSmsSender",
    "memory": "apps.core.sms_providers.InMemorySmsSender",
}
REAL_PROVIDERS = frozenset({"aggregator", "operator"})


class SmsStatus(enum.StrEnum):
    QUEUED = "queued"
    SENT = "sent"
    DELIVERED = "delivered"
    FAILED = "failed"
    UNKNOWN = "unknown"


FINAL_STATUSES = frozenset({SmsStatus.DELIVERED, SmsStatus.FAILED})


@dataclass(frozen=True)
class SmsAttempt:
    """Une tentative auprès d'un fournisseur (journal : jamais de texte ni de numéro)."""

    provider: str
    outcome: str  # success | temporary_error | permanent_error | skipped_circuit_open
    http_status: int | None = None
    duration_ms: int = 0
    error_type: str = ""

    def as_dict(self) -> dict[str, str | int | None]:
        return {
            "provider": self.provider,
            "outcome": self.outcome,
            "http_status": self.http_status,
            "duration_ms": self.duration_ms,
            "error_type": self.error_type,
        }


@dataclass(frozen=True)
class SmsSendResult:
    provider: str
    provider_message_id: str
    status: SmsStatus
    http_status: int | None = None
    attempts: tuple[SmsAttempt, ...] = ()


class SmsDeliveryError(Exception):
    """Le fournisseur n'a pas accepté le message. Le message ne contient ni texte ni numéro."""

    def __init__(
        self,
        message: str = "",
        *,
        error_type: str = "error",
        http_status: int | None = None,
        attempts: tuple[SmsAttempt, ...] = (),
    ) -> None:
        super().__init__(message)
        self.error_type = error_type
        self.http_status = http_status
        self.attempts = attempts


class SmsTemporaryError(SmsDeliveryError):
    """Erreur temporaire (5xx, 429, délai dépassé, réseau) : on bascule sur le suivant."""


class SmsPermanentError(SmsDeliveryError):
    """Refus définitif (validation, numéro refusé) : un autre fournisseur refuserait aussi."""


class SmsAllProvidersFailedError(SmsDeliveryError):
    """Tous les fournisseurs ont échoué (erreurs temporaires)."""


class SmsNotConfiguredError(SmsDeliveryError):
    """Aucun fournisseur SMS déclaré : rien n'est envoyé."""


class SmsProvider(Protocol):
    name: str

    def send(self, to: str, text: str, *, purpose: str) -> SmsSendResult:
        """Envoie `text` au numéro E.164 `to`. Lève `SmsTemporaryError` ou `SmsPermanentError`."""
        ...

    def status(self, provider_message_id: str) -> SmsStatus:
        """Statut normalisé d'un message déjà envoyé."""
        ...


SmsSender = SmsProvider  # alias de compatibilité avec le port de BE-011


def configured_provider_names() -> list[str]:
    names = [str(n).strip() for n in settings.SMS_PROVIDERS if str(n).strip()]
    if not names:
        raise ImproperlyConfigured("SMS_PROVIDERS doit lister au moins un fournisseur SMS.")
    return names


def sms_is_configured() -> bool:
    """Vrai si au moins un fournisseur est déclaré (peut être faux : `SMS_ALLOW_NO_PROVIDER`)."""
    return any(str(n).strip() for n in settings.SMS_PROVIDERS)


def provider_by_name(name: str) -> SmsProvider:
    path = PROVIDER_CLASSES.get(name)
    if path is None:
        raise ImproperlyConfigured(
            f"Fournisseur SMS inconnu : {name!r} (valeurs : {', '.join(sorted(PROVIDER_CLASSES))})."
        )
    provider: SmsProvider = import_string(path)()
    return provider


def get_sms_provider() -> SmsProvider:
    """Fournisseur composite à bascule automatique, dans l'ordre de `SMS_PROVIDERS`."""
    from .sms_failover import FailoverSmsProvider

    return FailoverSmsProvider([provider_by_name(n) for n in configured_provider_names()])
