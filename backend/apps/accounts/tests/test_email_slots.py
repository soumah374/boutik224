"""BE-014-a, contre-revue QA : le temps de livraison ne dit rien d'un numéro, et personne ne reste
sans code quand le worker des codes ne répond pas."""

import threading
import time
from pathlib import Path
from typing import cast
from unittest import mock

import pytest
import yaml
from django.conf import settings
from prometheus_client import REGISTRY

from apps.accounts import email_login, tasks, worker_health
from apps.accounts.models import User
from apps.core import tasks as core_tasks
from apps.core.mailer import EmailPermanentError, EmailTemporaryError, InMemoryEmailSender
from apps.core.redis_client import get_redis
from apps.core.sms import SmsPermanentError, SmsTemporaryError
from apps.core.sms_providers import InMemorySmsSender
from apps.core.tests.prod_env import boot_prod

from .email_helpers import CHANNELS_URL, give_email, member
from .factories import ModeratorFactory
from .otp_helpers import URL, code_in

pytestmark = pytest.mark.django_db

PHONE = "+224622500500"
CASES = ["unknown", "without_email", "with_email", "suspended", "team"]


def account(case: str) -> None:
    if case == "unknown":
        return
    if case == "team":
        give_email(cast(User, ModeratorFactory(verified=True, phone=PHONE)))
        return
    user = member(phone=PHONE)
    if case != "without_email":
        give_email(user)
    if case == "suspended":
        User.objects.filter(pk=user.pk).update(is_active=False)


def ask(client, channel="email"):
    response = client.post(
        URL, {"phone": PHONE, "channel": channel}, format="json", REMOTE_ADDR="10.5.5.5"
    )
    assert response.status_code == 202, response.content
    return response.json()["challenge_id"]


class Published:
    """Enregistre les publications sans les exécuter."""

    def __init__(self):
        self.calls = []
        self.patches = [
            mock.patch.object(task, "apply_async", side_effect=self._record(task))
            for task in (tasks.otp_slot, tasks.otp_fallback_check, tasks.send_otp_sms)
        ]

    def _record(self, task):
        def apply_async(*args, **kwargs):
            self.calls.append((task, kwargs))

        return apply_async

    def __enter__(self):
        for patch in self.patches:
            patch.start()
        return self

    def __exit__(self, *exc):
        for patch in self.patches:
            patch.stop()

    def shape(self):
        shape = []
        for task, kwargs in self.calls:
            queue = settings.CELERY_TASK_ROUTES.get(task.name, {}).get("queue", "default")
            shape.append((task.name.rsplit(".", 1)[1], queue, kwargs.get("countdown")))
        return shape

    def run(self, task):
        for called, kwargs in self.calls:
            if called is task:
                called.apply(args=kwargs["args"])


class Clock:
    def __init__(self):
        self.now = 1000.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


# ------------------------------------------------------------- même travail, même durée


@pytest.mark.parametrize("channel", ["email", "both"])
def test_same_tasks_queues_and_slot_duration_for_every_account(api_client, settings, channel):
    settings.OTP_SLOT_MS = 500
    seen = {}
    for case in CASES:
        get_redis().flushdb()
        User.objects.all().delete()
        account(case)
        clock = Clock()
        with Published() as published:
            ask(api_client, channel)
        with (
            mock.patch.object(email_login, "time", clock),
            mock.patch.object(email_login, "_spawn") as spawn,
        ):
            published.run(tasks.otp_slot)
        seen[case] = (published.shape(), round(clock.now - 1000.0, 6), spawn.call_count)
    expected = (
        [("otp_slot", "otp", None), ("otp_fallback_check", "default", 60)],
        0.5,
        1,
    )
    assert seen == dict.fromkeys(CASES, expected)


def test_the_slot_does_not_wait_for_a_slow_send(api_client, settings):
    settings.OTP_SLOT_MS = 100
    account("unknown")
    with Published() as published:
        ask(api_client)
    release = threading.Event()
    threads = []
    real_spawn = email_login._spawn

    def spawn(work):
        threads.append(real_spawn(work))
        return threads[-1]

    with (
        mock.patch.object(email_login, "send_sms", side_effect=lambda *a, **k: release.wait(10)),
        mock.patch.object(email_login, "_spawn", spawn),
    ):
        started = time.monotonic()
        published.run(tasks.otp_slot)
        elapsed = time.monotonic() - started
        assert threads[0].is_alive() and 0.1 <= elapsed < 2
        release.set()
        threads[0].join(5)
    assert not threads[0].is_alive()


def test_the_slot_lasts_the_same_when_the_account_cannot_be_read(api_client, settings):
    settings.OTP_SLOT_MS = 500
    with Published() as published:
        ask(api_client)
    clock = Clock()
    with (
        mock.patch.object(email_login, "time", clock),
        mock.patch.object(email_login, "_email_account", side_effect=RuntimeError("base")),
    ):
        published.run(tasks.otp_slot)
    assert clock.now - 1000.0 == pytest.approx(0.5)


def test_plain_sms_is_unchanged(api_client):
    account("with_email")
    with Published() as published:
        ask(api_client, "sms")
    assert published.shape() == [("send_otp_sms", "default", None)]


def test_sms_status_polling_never_shares_the_codes_workers():
    route = settings.CELERY_TASK_ROUTES[core_tasks.refresh_sms_statuses.name]
    assert route["queue"] == "notifications"


# ------------------------------------------------------------------------- repli par SMS


def fallbacks() -> float:
    return REGISTRY.get_sample_value("boutik_otp_fallback_total") or 0.0


@pytest.mark.parametrize("case", CASES)
def test_everyone_gets_an_sms_when_the_slot_never_runs(api_client, sms_outbox, case):
    account(case)
    before = fallbacks()
    with mock.patch.object(tasks.otp_slot, "apply_async"):
        ask(api_client)  # tâches exécutées sur place : le contrôle suit aussitôt
    assert [sms.to for sms in sms_outbox] == [PHONE] and fallbacks() == before + 1


def test_no_second_code_once_the_email_has_left(api_client, sms_outbox, email_outbox):
    account("with_email")
    before = fallbacks()
    ask(api_client)
    assert len(email_outbox) == 1 and sms_outbox == [] and fallbacks() == before


@pytest.mark.parametrize(("channel", "emails"), [("email", 0), ("both", 1)])
def test_a_late_slot_does_not_send_the_sms_twice(
    api_client, sms_outbox, email_outbox, channel, emails
):
    account("with_email")
    with Published() as published:
        ask(api_client, channel)
    published.run(tasks.otp_fallback_check)
    published.run(tasks.otp_slot)
    assert len(sms_outbox) == 1 and len(email_outbox) == emails


def test_a_redelivered_message_sends_nothing_twice(api_client, sms_outbox):
    account("unknown")
    with Published() as published:
        ask(api_client)
    for _ in range(2):
        published.run(tasks.otp_slot)
        published.run(tasks.otp_fallback_check)
    assert len(sms_outbox) == 1


def test_a_used_code_is_not_sent_again(api_client, sms_outbox):
    account("unknown")
    with Published() as published:
        challenge_id = ask(api_client)
    published.run(tasks.otp_slot)
    body = {
        "phone": PHONE,
        "code": code_in(sms_outbox[0].message),
        "challenge_id": challenge_id,
        "device_id": "1b6f3c1e-8a52-4d0a-9c1b-2f7e5a4d9c11",
    }
    assert api_client.post("/api/v1/auth/verify/", body, format="json").status_code == 200
    get_redis().delete(*get_redis().keys("otp:sent:*"))
    published.run(tasks.otp_fallback_check)
    assert len(sms_outbox) == 1


def test_the_code_outlives_the_fallback():
    assert settings.OTP_TTL_SECONDS - settings.OTP_EMAIL_FALLBACK_SECONDS >= 60


def test_a_failed_publication_of_the_check_does_not_lose_the_code(api_client, email_outbox):
    account("with_email")
    with mock.patch.object(tasks.otp_fallback_check, "apply_async", side_effect=OSError("broker")):
        ask(api_client)
    assert len(email_outbox) == 1


# ------------------------------------------------------- échecs et nouveaux essais d'envoi


@pytest.mark.parametrize(
    ("failure", "attempts"), [(EmailTemporaryError, 3), (EmailPermanentError, 1)]
)
def test_a_failed_email_is_retried_then_replaced_by_sms(
    api_client, settings, sms_outbox, failure, attempts
):
    settings.OTP_SMS_RETRY_DELAY = 0
    account("with_email")
    with mock.patch.object(email_login, "send_email", side_effect=failure("panne")) as send:
        ask(api_client)
    assert send.call_count == attempts and [sms.to for sms in sms_outbox] == [PHONE]


@pytest.mark.parametrize(("failure", "attempts"), [(SmsTemporaryError, 3), (SmsPermanentError, 1)])
def test_a_failed_sms_is_retried_and_the_code_kept(api_client, settings, failure, attempts):
    settings.OTP_SMS_RETRY_DELAY = 0
    account("unknown")
    with (
        mock.patch.object(email_login, "send_sms", side_effect=failure("panne")) as send,
        mock.patch.object(tasks.otp_fallback_check, "apply_async"),
    ):
        ask(api_client)
    assert send.call_count == attempts and get_redis().keys("otp:code:*")


def test_retries_stop_once_the_fallback_has_sent(api_client, settings, sms_outbox):
    settings.OTP_SMS_RETRY_DELAY = 0
    account("with_email")
    with Published() as published:
        ask(api_client)

    def fail_after_fallback(*args, **kwargs):
        published.run(tasks.otp_fallback_check)
        raise EmailTemporaryError("lent")

    with mock.patch.object(email_login, "send_email", side_effect=fail_after_fallback) as send:
        published.run(tasks.otp_slot)
    assert send.call_count == 1 and len(sms_outbox) == 1
    assert InMemoryEmailSender.sent == [] and InMemorySmsSender.sent


# ------------------------------------------------------------- signe de vie des workers


def test_email_is_announced_only_while_both_workers_answer(api_client):
    get_redis().delete(*[worker_health.key(queue) for queue in ("otp", "emails")])
    assert api_client.get(CHANNELS_URL).json() == {"sms": True, "email": False}
    tasks.otp_worker_heartbeat.apply()
    assert api_client.get(CHANNELS_URL).json()["email"] is False
    tasks.email_worker_heartbeat.apply()
    assert api_client.get(CHANNELS_URL).json()["email"] is True
    assert 0 < get_redis().ttl(worker_health.key("otp")) <= 90


def test_heartbeats_are_scheduled_on_their_queue_and_expire():
    for name, queue in (("otp_worker_heartbeat", "otp"), ("email_worker_heartbeat", "emails")):
        task = f"apps.accounts.tasks.{name}"
        (entry,) = [e for e in settings.CELERY_BEAT_SCHEDULE.values() if e["task"] == task]
        assert entry["schedule"] == 30 and entry["options"]["expires"] == 30
        assert settings.CELERY_TASK_ROUTES[task]["queue"] == queue


# ------------------------------------------------------------------------- exploitation


def test_compose_runs_a_worker_for_the_codes_and_exposes_its_metrics():
    compose = yaml.safe_load((Path(settings.BASE_DIR) / "compose.yaml").read_text())
    services = compose["services"]
    worker = services["worker-otp"]
    assert "-Q otp " in worker["command"] and "--concurrency=4" in worker["command"]
    directory = worker["environment"]["PROMETHEUS_MULTIPROC_DIR"]
    assert directory in services["api"]["environment"]["METRICS_EXTRA_MULTIPROC_DIRS"].split(",")
    assert any(v.startswith(f"metrics-otp:{directory}") for v in services["api"]["volumes"])


def test_alerts_cover_the_fallback_and_the_daily_ceiling():
    rules = (Path(settings.BASE_DIR) / "observability" / "alerts.yml").read_text()
    assert "boutik_otp_fallback_total" in rules
    assert 'boutik_quota_reached_total{scope="email_global"}' in rules


@pytest.mark.parametrize(
    ("name", "value"),
    [("OTP_SLOT_MS", "0"), ("OTP_SLOT_MS", "60000"), ("OTP_EMAIL_FALLBACK_SECONDS", "280")],
)
def test_timings_are_bounded_at_startup(name, value):
    result = boot_prod(**{name: value})
    assert result.returncode != 0
    assert name in result.stderr
