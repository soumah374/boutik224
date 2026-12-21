"""Fournisseur composite : bascule automatique, budget de temps et coupe-circuit.

Ordre de `settings.SMS_PROVIDERS` : le premier est le principal. Une erreur TEMPORAIRE
(`SmsTemporaryError` ou exception inattendue) fait passer au suivant ; une erreur DÉFINITIVE
(`SmsPermanentError` : numéro ou message refusé) est propagée sans bascule, car un autre
fournisseur refuserait aussi (et un second SMS coûterait pour rien). Chaque tentative est
consignée (`SmsAttempt`) et jointe au résultat ou à l'exception, pour le journal `SmsLog`.

Borne de temps : un envoi n'est jamais plus long que la somme, sur les fournisseurs tentés, de
(délai de connexion + délai de lecture) ; `SMS_FAILOVER_BUDGET_SECONDS` empêche en plus de
démarrer une tentative une fois le budget écoulé.

Coupe-circuit (Redis, `SMS_CIRCUIT_THRESHOLD` > 0) : après N erreurs temporaires dans la fenêtre,
le fournisseur est écarté pour `SMS_CIRCUIT_COOLDOWN_SECONDS` (s'il en reste d'autres). Redis
indisponible : le coupe-circuit est ignoré, l'envoi continue.
"""

from __future__ import annotations

import time
from collections.abc import Sequence
from dataclasses import replace

import redis
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from .redis_client import get_redis
from .sms import (
    SmsAllProvidersFailedError,
    SmsAttempt,
    SmsDeliveryError,
    SmsPermanentError,
    SmsProvider,
    SmsSendResult,
    SmsStatus,
)


class CircuitBreaker:
    """Mise à l'écart temporaire d'un fournisseur (compteur et drapeau dans Redis)."""

    @staticmethod
    def _enabled() -> bool:
        return int(settings.SMS_CIRCUIT_THRESHOLD) > 0

    def is_open(self, name: str) -> bool:
        if not self._enabled():
            return False
        try:
            return bool(get_redis().exists(f"sms:cb:open:{name}"))
        except redis.RedisError:
            return False

    def record_failure(self, name: str) -> None:
        if not self._enabled():
            return
        try:
            client = get_redis()
            fails_key = f"sms:cb:fails:{name}"
            count = int(client.incr(fails_key))
            if count == 1:
                client.expire(fails_key, int(settings.SMS_CIRCUIT_WINDOW_SECONDS))
            if count >= int(settings.SMS_CIRCUIT_THRESHOLD):
                client.set(
                    f"sms:cb:open:{name}", "1", ex=int(settings.SMS_CIRCUIT_COOLDOWN_SECONDS)
                )
                client.delete(fails_key)
        except redis.RedisError:
            return

    def record_success(self, name: str) -> None:
        if not self._enabled():
            return
        try:
            get_redis().delete(f"sms:cb:fails:{name}")
        except redis.RedisError:
            return


def _elapsed_ms(started: float) -> int:
    return max(0, int((time.monotonic() - started) * 1000))


class FailoverSmsProvider:
    name = "failover"

    def __init__(self, providers: Sequence[SmsProvider]) -> None:
        if not providers:
            raise ImproperlyConfigured("Au moins un fournisseur SMS est requis.")
        self.providers = list(providers)
        self._breaker = CircuitBreaker()

    def send(self, to: str, text: str, *, purpose: str) -> SmsSendResult:
        started = time.monotonic()
        budget = float(settings.SMS_FAILOVER_BUDGET_SECONDS)
        attempts: list[SmsAttempt] = []
        tried = False
        for provider in self._candidates(attempts):
            if tried and time.monotonic() - started >= budget:
                attempts.append(SmsAttempt(provider.name, "skipped_budget"))
                continue
            tried = True
            attempt_started = time.monotonic()
            try:
                result = provider.send(to, text, purpose=purpose)
            except SmsPermanentError as exc:
                attempts.append(self._failure(provider, "permanent_error", exc, attempt_started))
                exc.attempts = tuple(attempts)
                raise
            except SmsDeliveryError as exc:
                self._breaker.record_failure(provider.name)
                attempts.append(self._failure(provider, "temporary_error", exc, attempt_started))
            except (
                Exception
            ) as exc:  # défaut du fournisseur : traité comme temporaire, sans message
                self._breaker.record_failure(provider.name)
                attempts.append(
                    SmsAttempt(
                        provider.name,
                        "temporary_error",
                        duration_ms=_elapsed_ms(attempt_started),
                        error_type=type(exc).__name__,
                    )
                )
            else:
                self._breaker.record_success(provider.name)
                attempts.append(
                    SmsAttempt(
                        provider.name,
                        "success",
                        http_status=result.http_status,
                        duration_ms=_elapsed_ms(attempt_started),
                    )
                )
                return replace(result, attempts=tuple(attempts))
        raise SmsAllProvidersFailedError(
            "Tous les fournisseurs SMS ont échoué.",
            error_type="all_providers_failed",
            attempts=tuple(attempts),
        )

    def status(self, provider_message_id: str) -> SmsStatus:
        raise NotImplementedError("Interroger le fournisseur nommé dans le journal (SmsLog).")

    def _candidates(self, attempts: list[SmsAttempt]) -> list[SmsProvider]:
        """Fournisseurs à essayer ; ceux dont le circuit est ouvert sont écartés (journalisés)."""
        open_names = {p.name for p in self.providers if self._breaker.is_open(p.name)}
        if len(open_names) == len(self.providers):
            return list(self.providers)  # tous écartés : mieux vaut essayer que renoncer
        for provider in self.providers:
            if provider.name in open_names:
                attempts.append(SmsAttempt(provider.name, "skipped_circuit_open"))
        return [p for p in self.providers if p.name not in open_names]

    @staticmethod
    def _failure(
        provider: SmsProvider, outcome: str, exc: SmsDeliveryError, started: float
    ) -> SmsAttempt:
        return SmsAttempt(
            provider.name,
            outcome,
            http_status=exc.http_status,
            duration_ms=_elapsed_ms(started),
            error_type=exc.error_type,
        )
