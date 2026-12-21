"""Fournisseur composite : bascule sur erreur temporaire, pas sur erreur définitive, budget de
temps, coupe-circuit Redis."""

import pytest
import redis
from django.core.exceptions import ImproperlyConfigured

from apps.core.redis_client import get_redis
from apps.core.sms import (
    SmsAllProvidersFailedError,
    SmsPermanentError,
    SmsSendResult,
    SmsStatus,
    SmsTemporaryError,
)
from apps.core.sms_failover import FailoverSmsProvider


class Clock:
    now = 1000.0

    def monotonic(self) -> float:
        return self.now


class Fake:
    def __init__(self, name, outcome="ok", takes=0.0, clock=None):
        self.name = name
        self.outcome = outcome
        self.calls = 0
        self.takes = takes
        self.clock = clock

    def send(self, to, text, *, purpose):
        self.calls += 1
        if self.clock is not None:
            self.clock.now += self.takes
        if self.outcome == "temporary":
            raise SmsTemporaryError("x", error_type="http_5xx", http_status=503)
        if self.outcome == "permanent":
            raise SmsPermanentError("x", error_type="http_4xx", http_status=400)
        if self.outcome == "bug":
            raise ValueError("secret 481516 +224622123456")
        return SmsSendResult(
            provider=self.name, provider_message_id=f"{self.name}-1", status=SmsStatus.QUEUED
        )

    def status(self, provider_message_id):
        return SmsStatus.SENT


def send(*providers, **options):
    return FailoverSmsProvider(list(providers), **options).send("+224622123456", "t", purpose="otp")


@pytest.fixture(autouse=True)
def _no_circuit(settings):
    settings.SMS_CIRCUIT_THRESHOLD = 0
    settings.SMS_FAILOVER_BUDGET_SECONDS = 15.0


def test_primary_success_does_not_call_secondary():
    primary, secondary = Fake("a"), Fake("b")
    result = send(primary, secondary)
    assert (result.provider, secondary.calls) == ("a", 0)
    assert [(a.provider, a.outcome, a.http_status) for a in result.attempts] == [
        ("a", "success", None)
    ]


def test_temporary_error_of_primary_falls_back_to_secondary():
    primary, secondary = Fake("a", "temporary"), Fake("b")
    result = send(primary, secondary)
    assert (result.provider, result.provider_message_id) == ("b", "b-1")
    assert [(a.provider, a.outcome, a.http_status, a.error_type) for a in result.attempts] == [
        ("a", "temporary_error", 503, "http_5xx"),
        ("b", "success", None, ""),
    ]
    assert all(a.duration_ms >= 0 for a in result.attempts)


def test_permanent_error_does_not_fall_back():
    primary, secondary = Fake("a", "permanent"), Fake("b")
    with pytest.raises(SmsPermanentError) as excinfo:
        send(primary, secondary)
    assert secondary.calls == 0
    assert [(a.provider, a.outcome) for a in excinfo.value.attempts] == [("a", "permanent_error")]


def test_all_temporary_failures_raise_typed_error_with_every_attempt():
    with pytest.raises(SmsAllProvidersFailedError) as excinfo:
        send(Fake("a", "temporary"), Fake("b", "temporary"), Fake("c", "temporary"))
    assert [a.provider for a in excinfo.value.attempts] == ["a", "b", "c"]
    assert {a.outcome for a in excinfo.value.attempts} == {"temporary_error"}


def test_permanent_error_of_secondary_after_temporary_of_primary():
    with pytest.raises(SmsPermanentError) as excinfo:
        send(Fake("a", "temporary"), Fake("b", "permanent"), Fake("c"))
    assert [a.outcome for a in excinfo.value.attempts] == ["temporary_error", "permanent_error"]


def test_unexpected_exception_is_treated_as_temporary_without_leaking_its_message():
    result = send(Fake("a", "bug"), Fake("b"))
    assert result.provider == "b"
    assert result.attempts[0].error_type == "ValueError"
    assert "481516" not in repr(result.attempts)


def test_no_provider_is_a_configuration_error():
    with pytest.raises(ImproperlyConfigured):
        FailoverSmsProvider([])


def test_time_budget_stops_trying_more_providers(settings, monkeypatch):
    clock = Clock()
    monkeypatch.setattr("apps.core.sms_failover.time.monotonic", clock.monotonic)
    settings.SMS_FAILOVER_BUDGET_SECONDS = 5.0
    a = Fake("a", "temporary", takes=6.0, clock=clock)
    b = Fake("b", clock=clock)
    with pytest.raises(SmsAllProvidersFailedError) as excinfo:
        send(a, b)
    assert b.calls == 0
    assert [(x.provider, x.outcome) for x in excinfo.value.attempts] == [
        ("a", "temporary_error"),
        ("b", "skipped_budget"),
    ]


# ------------------------------------------------------------------ coupe-circuit


@pytest.fixture
def circuit(settings):
    settings.SMS_CIRCUIT_THRESHOLD = 2
    settings.SMS_CIRCUIT_WINDOW_SECONDS = 60
    settings.SMS_CIRCUIT_COOLDOWN_SECONDS = 120


def test_provider_is_set_aside_after_threshold_failures(circuit):
    primary, secondary = Fake("a", "temporary"), Fake("b")
    send(primary, secondary)
    send(primary, secondary)
    assert primary.calls == 2
    result = send(primary, secondary)
    assert primary.calls == 2  # écarté : plus d'appel
    assert [(a.provider, a.outcome) for a in result.attempts] == [
        ("a", "skipped_circuit_open"),
        ("b", "success"),
    ]


def test_open_circuit_has_a_cooldown_ttl(circuit):
    primary = Fake("a", "temporary")
    send(primary, Fake("b"))
    send(primary, Fake("b"))
    ttl = get_redis().ttl("sms:cb:open:a")
    assert 0 < ttl <= 120


def test_success_resets_the_failure_counter(circuit):
    flaky = Fake("a", "temporary")
    send(flaky, Fake("b"))
    flaky.outcome = "ok"
    send(flaky, Fake("b"))
    flaky.outcome = "temporary"
    send(flaky, Fake("b"))
    assert get_redis().exists("sms:cb:open:a") == 0  # 1 échec, remise à zéro, 1 échec


def test_permanent_errors_do_not_open_the_circuit(circuit):
    primary = Fake("a", "permanent")
    for _ in range(3):
        with pytest.raises(SmsPermanentError):
            send(primary, Fake("b"))
    assert primary.calls == 3


def test_when_every_provider_is_open_they_are_tried_anyway(circuit):
    a, b = Fake("a", "temporary"), Fake("b", "temporary")
    for _ in range(2):
        with pytest.raises(SmsAllProvidersFailedError):
            send(a, b)
    a.outcome = "ok"
    result = send(a, b)
    assert result.provider == "a"


def test_redis_failure_disables_the_circuit_breaker_silently(circuit, monkeypatch):
    def broken():
        raise redis.ConnectionError("down")

    monkeypatch.setattr("apps.core.sms_failover.get_redis", broken)
    result = send(Fake("a", "temporary"), Fake("b"))
    assert result.provider == "b"


def test_threshold_zero_disables_the_circuit(settings):
    settings.SMS_CIRCUIT_THRESHOLD = 0
    primary = Fake("a", "temporary")
    for _ in range(10):
        send(primary, Fake("b"))
    assert primary.calls == 10
    assert get_redis().keys("sms:cb:*") == []


def test_composite_has_no_status_of_its_own():
    with pytest.raises(NotImplementedError):
        FailoverSmsProvider([Fake("a")]).status("x")
