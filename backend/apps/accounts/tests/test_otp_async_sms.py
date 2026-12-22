"""BE-011-a / M2 : le SMS du code OTP part en arrière-plan, sans dépendre de la réponse HTTP."""

import json
import logging
from unittest import mock

import pytest
import redis

from apps.accounts import services, tasks
from apps.accounts.tests.otp_helpers import PHONE, code_in, request_otp, stored_entry
from apps.core.crypto import blind_index, encrypt
from apps.core.redis_client import get_redis
from apps.core.sms import SmsDeliveryError, SmsPermanentError
from apps.core.sms_providers import InMemorySmsSender

pytestmark = pytest.mark.django_db

PHONE_DIGITS = "622123456"
DELIVERY = "0b6f3c1e-8a52-4d0a-9c1b-2f7e5a4d9c11"


class RecordingQueue:
    """Remplace `apply_async` : la requête ne doit faire que publier un message."""

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def __call__(self, args=None, kwargs=None, **options):
        self.calls.append({"args": args, "kwargs": kwargs, **options})


@pytest.fixture
def queue(monkeypatch) -> RecordingQueue:
    recorder = RecordingQueue()
    monkeypatch.setattr(tasks.send_otp_sms, "apply_async", recorder)
    return recorder


def failing_provider(monkeypatch, *, failures: int | None = None):
    """Fournisseur qui échoue `failures` fois (toujours si None) puis réussit."""
    calls: list[str] = []
    real = InMemorySmsSender()

    class Flaky:
        def send(self, to, message, *, purpose):
            calls.append(to)
            if failures is None or len(calls) <= failures:
                raise SmsDeliveryError("fournisseur indisponible")
            return real.send(to, message, purpose=purpose)

    monkeypatch.setattr("apps.core.sms_service.get_sms_provider", lambda: Flaky())
    return calls


def deliver(queue_call) -> None:
    """Exécute le message publié, comme le ferait un worker."""
    tasks.send_otp_sms.apply(args=queue_call["args"], kwargs=queue_call["kwargs"])


# ------------------------------------------------- la requête ne dépend plus du fournisseur


def test_request_returns_202_without_calling_the_provider(api_client, queue, monkeypatch):
    calls = failing_provider(monkeypatch)
    response = request_otp(api_client)
    assert response.status_code == 202
    assert response.json() == {"expires_in": 300}
    assert calls == []  # aucun appel fournisseur dans la requête
    assert len(queue.calls) == 1


def test_published_message_goes_to_default_queue_and_expires_with_the_code(
    api_client, queue, settings
):
    settings.OTP_TTL_SECONDS = 120
    request_otp(api_client)
    options = queue.calls[0]
    assert options["expires"] == 120
    assert options.get("queue", "default") == "default"
    assert options["retry_policy"]["max_retries"] <= 3  # publication bornée : latence maîtrisée


def test_published_message_contains_neither_code_nor_phone(api_client, queue):
    request_otp(api_client)
    published = json.dumps(queue.calls[0], default=str)
    InMemorySmsSender.clear()
    # le code est connu : celui du hash stocké est retrouvé en l'exécutant
    deliver(queue.calls[0])
    code = code_in(InMemorySmsSender.sent[-1].message)
    for secret in (code, PHONE_DIGITS, "+224", "Boutik224", "votre code"):
        assert secret not in published
    assert queue.calls[0]["args"][0]  # identifiant de livraison présent


def test_worker_sends_the_sms_to_the_normalized_number(api_client, queue, sms_outbox):
    request_otp(api_client, "622 12 34 56")
    assert sms_outbox == []
    deliver(queue.calls[0])
    assert [m.to for m in sms_outbox] == [PHONE]
    assert code_in(sms_outbox[0].message)
    assert stored_entry()  # le code reste valide après l'envoi


def test_eager_mode_still_delivers_in_the_same_flow(api_client, sms_outbox):
    assert request_otp(api_client).status_code == 202
    assert len(sms_outbox) == 1


# ------------------------------------------------------------- broker indisponible


def test_broker_down_is_503_discards_the_code_and_sends_nothing(
    api_client, monkeypatch, sms_outbox, caplog
):
    caplog.set_level(logging.DEBUG)

    def boom(*args, **kwargs):
        raise ConnectionError("amqp://boutik:secret@rabbitmq down")

    monkeypatch.setattr(tasks.send_otp_sms, "apply_async", boom)
    response = request_otp(api_client)
    assert response.status_code == 503
    assert response.json()["code"] == "otp_unavailable"
    assert list(get_redis().keys("otp:code:*")) == []
    assert sms_outbox == []
    logged = "\n".join(r.getMessage() + repr(r.__dict__) for r in caplog.records)
    assert "secret" not in logged
    assert PHONE_DIGITS not in logged
    assert any(r.getMessage() == "otp_enqueue_failed" for r in caplog.records)


def test_broker_down_still_consumes_the_quota(api_client, monkeypatch):
    monkeypatch.setattr(
        tasks.send_otp_sms, "apply_async", mock.Mock(side_effect=ConnectionError("x"))
    )
    for _ in range(3):
        assert request_otp(api_client).status_code == 503
    assert request_otp(api_client).status_code == 429


def test_broker_down_and_redis_discard_failing_still_503(api_client, monkeypatch):
    monkeypatch.setattr(
        tasks.send_otp_sms, "apply_async", mock.Mock(side_effect=ConnectionError("x"))
    )
    monkeypatch.setattr(
        "apps.accounts.services.otp.discard_code", mock.Mock(side_effect=redis.ConnectionError("x"))
    )
    assert request_otp(api_client).status_code == 503


# ------------------------------------------------------------- réessais bornés


def test_provider_failure_returns_202_and_retries_a_bounded_number_of_times(
    api_client, monkeypatch, settings
):
    settings.OTP_SMS_MAX_ATTEMPTS = 3
    calls = failing_provider(monkeypatch)
    response = request_otp(api_client)
    assert response.status_code == 202  # la réponse ne dépend plus du fournisseur
    assert len(calls) == 3
    assert list(get_redis().keys("otp:code:*")) == []  # code inutilisable supprimé


@pytest.mark.parametrize("attempts", [1, 2, 5])
def test_attempts_follow_the_setting(api_client, monkeypatch, settings, attempts):
    settings.OTP_SMS_MAX_ATTEMPTS = attempts
    calls = failing_provider(monkeypatch)
    request_otp(api_client)
    assert len(calls) == attempts


def test_a_later_attempt_succeeds_and_keeps_the_code(api_client, monkeypatch, sms_outbox):
    calls = failing_provider(monkeypatch, failures=1)
    assert request_otp(api_client).status_code == 202
    assert len(calls) == 2
    assert len(sms_outbox) == 1
    assert stored_entry()


def test_permanent_refusal_is_not_retried(api_client, monkeypatch, settings):
    settings.OTP_SMS_MAX_ATTEMPTS = 3
    calls: list[str] = []

    class Refusing:
        def send(self, to, message, *, purpose):
            calls.append(to)
            raise SmsPermanentError("refus définitif")

    monkeypatch.setattr("apps.core.sms_service.get_sms_provider", lambda: Refusing())
    assert request_otp(api_client).status_code == 202
    assert len(calls) == 1  # un autre essai serait refusé aussi : inutile (et coûteux)
    assert list(get_redis().keys("otp:code:*")) == []


def test_retry_delay_grows_and_is_configurable(monkeypatch, settings):
    settings.OTP_SMS_RETRY_DELAY = 4.0
    settings.OTP_SMS_MAX_ATTEMPTS = 4
    failing_provider(monkeypatch)
    _store("123456")
    token = _token(PHONE, "123456")
    countdowns: list[float] = []

    def fake_retry(**kwargs):
        countdowns.append(kwargs["countdown"])
        return RuntimeError("retry")

    monkeypatch.setattr(tasks.send_otp_sms, "retry", fake_retry)
    for retries in (0, 1, 2):
        tasks.send_otp_sms.apply(args=[DELIVERY, token], retries=retries)
    assert countdowns == [4.0, 8.0, 16.0]


def test_final_failure_is_logged_and_counted_without_secret(
    api_client, monkeypatch, caplog, settings
):
    caplog.set_level(logging.DEBUG)
    settings.OTP_SMS_MAX_ATTEMPTS = 2
    failing_provider(monkeypatch)
    request_otp(api_client)
    final = [r for r in caplog.records if r.getMessage() == "otp_sms_failed"]
    assert len(final) == 1
    assert final[0].error_type == "SmsDeliveryError"
    rendered = "\n".join(r.getMessage() + repr(r.__dict__) for r in caplog.records)
    assert PHONE_DIGITS not in rendered
    assert "+224" not in rendered


def test_final_failure_does_not_discard_a_newer_code(api_client, queue, monkeypatch, settings):
    settings.OTP_SMS_MAX_ATTEMPTS = 1
    request_otp(api_client)
    first = queue.calls[0]
    newer: dict = {}

    class ReplacedDuringSend:
        def send(self, to, message, *, purpose):
            request_otp(api_client)  # nouvelle demande pendant l'envoi : remplace le code
            newer.update(stored_entry())
            raise SmsDeliveryError("indisponible")

    monkeypatch.setattr("apps.core.sms_service.get_sms_provider", lambda: ReplacedDuringSend())
    deliver(first)  # l'ancien message échoue : le nouveau code ne doit pas être touché
    assert newer
    assert stored_entry() == newer


def test_discard_if_current_retries_on_conflict_then_gives_up():
    from apps.accounts import otp

    _store("123456")
    phone_hash = blind_index(PHONE)
    pipe = mock.MagicMock()
    pipe.__enter__.return_value = pipe
    pipe.hget.return_value = otp.code_hash(phone_hash, "123456")
    pipe.execute.side_effect = redis.WatchError()
    client = mock.Mock()
    client.pipeline.return_value = pipe
    with (
        mock.patch("apps.accounts.otp.get_redis", return_value=client),
        pytest.raises(redis.WatchError),
    ):
        otp.discard_if_current(phone_hash, "123456")
    assert pipe.execute.call_count == otp.MAX_WATCH_RETRIES


def test_abandoned_redelivery_is_reported_and_counted(monkeypatch):
    from prometheus_client import REGISTRY

    _store("123456")
    monkeypatch.setattr(
        services, "deliver_otp_sms", lambda *args, **kwargs: services.OtpSmsOutcome.ABANDONED
    )
    before = REGISTRY.get_sample_value("boutik_otp_sms_failed_total") or 0.0
    result = tasks.send_otp_sms.apply(args=[DELIVERY, _token(PHONE, "123456")])
    assert result.result == "abandoned"
    assert (REGISTRY.get_sample_value("boutik_otp_sms_failed_total") or 0.0) == before + 1
    assert list(get_redis().keys("otp:code:*")) == []


# -------------------------------------------------------- idempotence et code périmé


def _token(phone: str, code: str) -> str:
    return encrypt(json.dumps({"p": phone, "c": code}))


def _store(code: str, phone: str = PHONE) -> None:
    from apps.accounts import otp

    otp.store_code(blind_index(phone), code)


def test_message_for_a_replaced_code_is_not_sent(api_client, queue, sms_outbox):
    request_otp(api_client)
    old = queue.calls[0]
    request_otp(api_client)
    deliver(old)
    assert sms_outbox == []  # l'ancien code n'est plus valable : inutile (et trompeur) de l'envoyer
    deliver(queue.calls[1])
    assert len(sms_outbox) == 1


def test_message_for_an_expired_code_is_not_sent(api_client, queue, sms_outbox):
    request_otp(api_client)
    get_redis().flushall()  # TTL écoulé
    deliver(queue.calls[0])
    assert sms_outbox == []


def test_same_message_delivered_twice_sends_one_sms(api_client, queue, sms_outbox):
    request_otp(api_client)
    deliver(queue.calls[0])
    deliver(queue.calls[0])
    assert len(sms_outbox) == 1


def test_redelivery_is_bounded(monkeypatch, settings):
    settings.OTP_SMS_MAX_ATTEMPTS = 3
    _store("123456")
    token = _token(PHONE, "123456")
    calls = failing_provider(monkeypatch)
    for _ in range(2):
        with pytest.raises(SmsDeliveryError):
            services.deliver_otp_sms(DELIVERY, token, redelivered=True)
    outcome = services.deliver_otp_sms(DELIVERY, token, redelivered=True)
    assert outcome is services.OtpSmsOutcome.ABANDONED
    assert len(calls) == 2  # le message qui revient en boucle n'appelle plus le fournisseur


def test_tampered_or_foreign_token_is_dropped_without_sending(sms_outbox, caplog):
    caplog.set_level(logging.DEBUG)
    for token in ("n'importe quoi", encrypt("pas du json"), encrypt('{"p": "+224622123456"}')):
        result = tasks.send_otp_sms.apply(args=[DELIVERY, token])
        assert result.successful()
        assert result.result == "invalid"
    assert sms_outbox == []


def test_invalid_delivery_id_is_dropped(sms_outbox):
    _store("123456")
    result = tasks.send_otp_sms.apply(args=["pas-un-uuid", _token(PHONE, "123456")])
    assert result.result == "invalid"
    assert sms_outbox == []


# --------------------------------------------------------------------- secret


def test_redis_holds_no_clear_code_or_phone_after_delivery(api_client, queue, sms_outbox):
    from apps.accounts.tests.otp_helpers import all_redis_content

    request_otp(api_client)
    deliver(queue.calls[0])
    code = code_in(sms_outbox[-1].message)
    content = all_redis_content()
    assert code not in content
    assert PHONE_DIGITS not in content


def test_worker_logs_hold_no_code_or_phone(api_client, queue, caplog, sms_outbox):
    caplog.set_level(logging.DEBUG)
    request_otp(api_client)
    deliver(queue.calls[0])
    code = code_in(sms_outbox[-1].message)
    rendered = "\n".join(r.getMessage() + repr(r.__dict__) for r in caplog.records)
    assert code not in rendered
    assert PHONE_DIGITS not in rendered


def test_task_redis_failure_is_retried_not_lost(api_client, queue, sms_outbox, monkeypatch):
    request_otp(api_client)
    broken = mock.Mock(side_effect=redis.ConnectionError("down"))
    monkeypatch.setattr("apps.accounts.services.otp.is_current_code", broken)
    deliver(queue.calls[0])
    assert sms_outbox == []
    assert broken.call_count == 3  # essais bornés (OTP_SMS_MAX_ATTEMPTS)


def test_settings_defaults(settings):
    assert settings.OTP_SMS_MAX_ATTEMPTS == 3
    assert settings.OTP_SMS_RETRY_DELAY == 5.0
