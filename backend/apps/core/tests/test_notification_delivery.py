"""BE-061 : choix du canal, idempotence, consentement, nouvelles tentatives, purge."""

import logging
import threading
from datetime import timedelta

import pytest
from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from apps.accounts import services as account_services
from apps.accounts.tests.factories import UserFactory
from apps.core.models import DeviceToken, Notification, OutboxEvent, SmsLog
from apps.core.notifications import fcm, handlers, services, tasks, templates
from apps.core.sms import SmsTemporaryError
from apps.core.sms_providers import InMemorySmsSender

from .notification_helpers import fcm_token, session

pytestmark = pytest.mark.django_db
State = Notification.State


class FakePush:
    def __init__(self):
        self.sent = []
        self.keys = []
        self.outcomes = {}
        self.configured = True

    def send(self, token, *, title, body, data, key):
        self.keys.append(key)
        self.sent.append((token, title, body, data))
        return self.outcomes.get(token, fcm.Outcome.SENT)


@pytest.fixture
def push(monkeypatch):
    fake = FakePush()
    monkeypatch.setattr(fcm, "is_configured", lambda: fake.configured)
    monkeypatch.setattr(fcm, "send", fake.send)
    return fake


@pytest.fixture
def sms_template(monkeypatch):
    template = templates.Template(
        name="test_sms",
        category=templates.SERVICE,
        title="Essai",
        body=lambda context: "Essai.",
        sms_allowed=True,
    )
    monkeypatch.setitem(templates.TEMPLATES, template.name, template)
    return template.name


@pytest.fixture
def marketing_template(monkeypatch):
    template = templates.Template(
        name="test_promo",
        category=templates.MARKETING,
        title="Promo",
        body=lambda context: "Promo.",
        sms_allowed=True,
    )
    monkeypatch.setitem(templates.TEMPLATES, template.name, template)
    return template.name


def with_token(label="a", user=None):
    user, device, _ = session(user)
    assert services.register_token(user.pk, device.pk, fcm_token(label))
    return user


def notify(user, template="listing_expired", context=None, key="k1"):
    context = {"count": 2} if context is None and template == "listing_expired" else context
    services.notify(user.pk, template, context or {}, key)
    return Notification.objects.filter(user=user, dedup_key=key).first()


def deliver(row):
    tasks.deliver_notification(row.pk)
    row.refresh_from_db()
    return row


def make_due(row):
    Notification.objects.filter(pk=row.pk).update(next_attempt_at=timezone.now())


# ------------------------------------------------------------------ demande
def test_notify_records_a_pending_row_and_an_outbox_event_without_personal_data():
    row = notify(with_token())

    assert (row.state, row.channel, row.attempts) == (State.PENDING, "", 0)
    event = OutboxEvent.objects.get(event_type="notification.requested")
    assert event.payload == {"version": 1, "notification_id": row.pk}


def test_the_same_key_gives_one_notification_only(push):
    user = with_token()

    assert services.notify(user.pk, "listing_expired", {"count": 2}, "k1") is True
    assert services.notify(user.pk, "listing_expired", {"count": 2}, "k1") is False

    assert Notification.objects.count() == 1
    assert OutboxEvent.objects.filter(event_type="notification.requested").count() == 1


def test_uniqueness_is_guaranteed_by_the_database():
    row = notify(with_token())

    with pytest.raises(IntegrityError), transaction.atomic():
        Notification.objects.create(
            user_id=row.user_id, template=row.template, category=row.category, dedup_key="k1"
        )


@pytest.mark.parametrize(
    "template, context, key",
    [
        ("unknown", {}, "k"),
        ("listing_expired", {}, "k"),
        ("listing_expired", {"count": 1, "phone": "x"}, "k"),
        ("listing_expired", {"count": [1]}, "k"),
        ("listing_expired", {"count": 1}, ""),
        ("listing_expired", {"count": 1}, "k" * 151),
    ],
)
def test_a_programming_error_of_the_caller_is_refused(template, context, key):
    user = UserFactory()

    with pytest.raises(ValueError):
        services.notify(user.pk, template, context, key)


def test_nothing_is_recorded_for_a_deleted_or_unknown_account():
    user = UserFactory()
    account_services.anonymize_account(user)

    assert services.notify(user.pk, "listing_expired", {"count": 1}, "k") is False
    assert services.notify(10**9, "listing_expired", {"count": 1}, "k") is False
    assert not Notification.objects.exists()


def test_the_outbox_consumer_queues_the_delivery(push):
    row = notify(with_token())

    handlers.on_notification_requested("evt", {"version": 1, "notification_id": row.pk})

    row.refresh_from_db()
    assert row.state == State.SENT


# ------------------------------------------------------------------ canal
def test_push_first_and_no_sms(push, sms_template):
    user = with_token()

    row = deliver(notify(user, sms_template))

    assert (row.state, row.channel) == (State.SENT, "push")
    assert push.sent == [(fcm_token(), "Essai", "Essai.", {"template": sms_template})]
    assert InMemorySmsSender.sent == []
    assert row.finished_at is not None


def test_each_notification_has_its_own_grouping_key(push):
    user = with_token()

    first = deliver(notify(user, key="k1"))
    second = deliver(notify(user, key="k2"))

    assert push.keys == [f"notification-{first.pk}", f"notification-{second.pk}"]


def test_the_context_is_not_kept_once_sent(push):
    row = deliver(notify(with_token()))

    assert row.context == {}


def test_every_device_of_the_account_is_notified(push):
    user = with_token("a")
    with_token("b", user)

    deliver(notify(user))

    assert sorted(token for token, *_ in push.sent) == [fcm_token("a"), fcm_token("b")]


def test_sms_when_there_is_no_token_and_the_template_allows_it(push, sms_template):
    user = UserFactory()

    row = deliver(notify(user, sms_template))

    assert (row.state, row.channel) == (State.SENT, "sms")
    assert [(sms.to, sms.message) for sms in InMemorySmsSender.sent] == [
        (user.phone, "Boutik224 : Essai.")
    ]
    assert SmsLog.objects.get().purpose == "notification"


def test_no_sms_by_default(push):
    row = deliver(notify(UserFactory()))

    assert (row.state, row.reason) == (State.SKIPPED, "no_push_token")
    assert InMemorySmsSender.sent == []


def test_the_token_of_a_disconnected_device_is_not_used(push):
    user, device, _ = session()
    services.register_token(user.pk, device.pk, fcm_token())
    device.revoke()

    row = deliver(notify(user))

    assert push.sent == []
    assert row.state == State.SKIPPED


def test_a_disabled_push_falls_back_to_sms_only_if_allowed(push, sms_template):
    push.configured = False
    user = with_token()

    refused = deliver(notify(user, key="k1"))
    allowed = deliver(notify(user, sms_template, key="k2"))

    assert push.sent == []
    assert (refused.state, refused.reason) == (State.SKIPPED, "push_disabled")
    assert (allowed.state, allowed.channel) == (State.SENT, "sms")
    assert len(InMemorySmsSender.sent) == 1


def test_an_invalid_token_is_deleted_and_the_sms_takes_over(push, sms_template):
    user = with_token()
    push.outcomes[fcm_token()] = fcm.Outcome.INVALID_TOKEN

    row = deliver(notify(user, sms_template))

    assert not DeviceToken.objects.exists()
    assert (row.state, row.channel) == (State.SENT, "sms")


def test_an_invalid_token_is_deleted_without_sms_when_not_allowed(push):
    user = with_token()
    push.outcomes[fcm_token()] = fcm.Outcome.INVALID_TOKEN

    row = deliver(notify(user))

    assert not DeviceToken.objects.exists()
    assert (row.state, row.reason) == (State.FAILED, "push_failed")


def test_one_delivered_device_is_enough(push, sms_template):
    user = with_token("a")
    with_token("b", user)
    push.outcomes[fcm_token("a")] = fcm.Outcome.UNAVAILABLE

    row = deliver(notify(user, sms_template))

    assert (row.state, row.channel) == (State.SENT, "push")
    assert InMemorySmsSender.sent == []


# ------------------------------------------------------------------ nouvelles tentatives
def test_a_push_outage_is_retried_later_with_a_growing_delay(push, settings, monkeypatch):
    settings.NOTIFICATION_RETRY_DELAY = 60
    delays = []
    monkeypatch.setattr(
        tasks.deliver_notification, "apply_async", lambda **kw: delays.append(kw["countdown"])
    )
    push.outcomes[fcm_token()] = fcm.Outcome.UNAVAILABLE
    row = deliver(notify(with_token()))

    assert (row.state, row.attempts) == (State.PENDING, 1)
    assert row.next_attempt_at > timezone.now() + timedelta(seconds=50)
    deliver(row)  # trop tôt : rien
    assert len(push.sent) == 1

    make_due(row)
    deliver(row)

    assert delays == [60, 120]


def test_a_lasting_outage_ends_with_the_sms_fallback_only_then(push, sms_template, settings):
    settings.NOTIFICATION_MAX_ATTEMPTS = 3
    push.outcomes[fcm_token()] = fcm.Outcome.UNAVAILABLE
    row = notify(with_token(), sms_template)

    for attempt in range(1, 4):
        make_due(row)
        deliver(row)
        assert len(InMemorySmsSender.sent) == (1 if attempt == 3 else 0)

    assert (row.state, row.channel, row.attempts) == (State.SENT, "sms", 3)


def test_a_rejected_push_is_not_retried(push):
    push.outcomes[fcm_token()] = fcm.Outcome.REJECTED

    row = deliver(notify(with_token()))

    assert (row.state, row.attempts) == (State.FAILED, 1)
    assert DeviceToken.objects.exists()


def test_a_failed_sms_is_not_sent_again(push, sms_template):
    InMemorySmsSender.failure = SmsTemporaryError("x", error_type="timeout")

    row = deliver(notify(UserFactory(), sms_template))

    assert (row.state, row.channel, row.reason) == (State.FAILED, "sms", "sms_failed")


def test_a_replayed_delivery_sends_nothing_more(push):
    row = deliver(notify(with_token()))

    deliver(row)

    assert len(push.sent) == 1


# ------------------------------------------------------------------ consentement et compte
def test_marketing_is_not_sent_without_consent(push, marketing_template):
    user = with_token()

    row = deliver(notify(user, marketing_template))

    assert (row.state, row.reason) == (State.SKIPPED, "no_consent")
    assert push.sent == [] and InMemorySmsSender.sent == []


def test_marketing_is_sent_with_consent(push, marketing_template):
    user = with_token()
    account_services.set_marketing_consent(user, True)

    assert deliver(notify(user, marketing_template)).state == State.SENT


def test_consent_is_read_when_sending_not_when_requesting(push, marketing_template):
    user = with_token()
    account_services.set_marketing_consent(user, True)
    row = notify(user, marketing_template)

    account_services.set_marketing_consent(user, False)

    assert deliver(row).state == State.SKIPPED
    assert push.sent == []


def test_service_messages_do_not_need_consent(push):
    assert deliver(notify(with_token())).state == State.SENT


def test_a_disabled_account_receives_nothing(push, sms_template):
    user = with_token()
    row = notify(user, sms_template)
    user.is_active = False
    user.save(update_fields=["is_active"])

    assert deliver(row).state == State.SKIPPED
    assert push.sent == [] and InMemorySmsSender.sent == []


def test_deleting_the_account_erases_its_history(push):
    user = with_token()
    notify(user)

    account_services.anonymize_account(user)

    assert not Notification.objects.exists()


def test_nothing_personal_is_logged(push, sms_template, caplog):
    caplog.set_level(logging.DEBUG)
    push.outcomes[fcm_token()] = fcm.Outcome.INVALID_TOKEN
    user = with_token()

    deliver(notify(user, sms_template))

    assert "APA91b" not in caplog.text
    assert user.phone not in caplog.text


# ------------------------------------------------------------------ états, reprise, purge
ALLOWED = {
    (State.PENDING, State.SENDING),
    (State.SENDING, State.PENDING),
    (State.SENDING, State.SENT),
    (State.SENDING, State.FAILED),
    (State.SENDING, State.SKIPPED),
}


@pytest.mark.parametrize("source", list(State))
@pytest.mark.parametrize("target", list(State))
def test_state_transitions(source, target):
    row = Notification(state=source)

    if (source, target) in ALLOWED:
        row.transition_to(target)
        assert row.state == target
    else:
        with pytest.raises(services.NotificationTransitionError):
            row.transition_to(target)


def test_the_sweeper_requeues_a_lost_notification(push):
    row = notify(with_token())
    Notification.objects.filter(pk=row.pk).update(
        next_attempt_at=timezone.now() - timedelta(minutes=5)
    )

    assert tasks.resume_notifications() == 1

    row.refresh_from_db()
    assert row.state == State.SENT


@pytest.mark.parametrize(
    "channel, attempts, state", [("", 1, State.SENT), ("sms", 1, State.FAILED), ("", 5, "failed")]
)
def test_an_interrupted_delivery_never_repeats_an_sms(push, channel, attempts, state):
    row = notify(with_token())
    Notification.objects.filter(pk=row.pk).update(
        state=State.SENDING,
        channel=channel,
        attempts=attempts,
        next_attempt_at=timezone.now() - timedelta(seconds=1),
    )

    tasks.resume_notifications()

    row.refresh_from_db()
    assert row.state == state
    assert InMemorySmsSender.sent == []


def test_the_sweeper_publications_expire_and_take_the_oldest_first(push, monkeypatch):
    published = []
    monkeypatch.setattr(
        tasks.deliver_notification, "apply_async", lambda **kw: published.append(kw)
    )
    monkeypatch.setattr(tasks, "SWEEP_BATCH_SIZE", 1)
    recent, old = notify(with_token(), key="a"), notify(UserFactory(), key="b")
    for row, minutes in ((recent, 5), (old, 50)):
        Notification.objects.filter(pk=row.pk).update(
            next_attempt_at=timezone.now() - timedelta(minutes=minutes)
        )
    published.clear()

    tasks.resume_notifications()

    assert published == [{"args": [old.pk], "expires": 60}]


def test_an_interrupted_delivery_given_up_is_logged(push, caplog):
    caplog.set_level(logging.INFO)
    row = notify(with_token())
    Notification.objects.filter(pk=row.pk).update(
        state=State.SENDING, channel="sms", attempts=1, next_attempt_at=timezone.now()
    )

    tasks.resume_notifications()

    logged = [r for r in caplog.records if r.message == "notification_interrupted"]
    assert [r.notification_id for r in logged] == [row.pk]


def test_old_history_is_purged(push, settings):
    settings.NOTIFICATION_RETENTION_DAYS = 30
    old = notify(with_token(), key="old")
    recent = notify(UserFactory(), key="recent")
    Notification.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=31))

    assert tasks.purge_notifications() == 1
    assert list(Notification.objects.values_list("pk", flat=True)) == [recent.pk]


def test_beat_runs_the_sweeper_and_the_purge(settings):
    scheduled = {entry["task"] for entry in settings.CELERY_BEAT_SCHEDULE.values()}

    assert {tasks.resume_notifications.name, tasks.purge_notifications.name} <= scheduled


# ------------------------------------------------------------------ modèles de messages
@pytest.mark.parametrize("name", ["listing_expired", "listing_archived"])
@pytest.mark.parametrize("count", [1, 999])
def test_messages_are_short_french_and_gsm7(name, count):
    template = templates.TEMPLATES[name]
    text = templates.sms_text(template.body({"count": count}))

    assert len(text) <= 160
    assert templates.is_gsm7(text)
    assert str(count) in text
    assert template.category == templates.SERVICE
    assert template.sms_allowed is False


def test_gsm7_detection():
    assert templates.is_gsm7("été à côté".replace("ô", "o"))
    assert not templates.is_gsm7("côté")


@pytest.mark.django_db(transaction=True)
def test_two_workers_on_the_same_notification_send_it_once(push):
    row = notify(with_token())
    barrier = threading.Barrier(2, timeout=10)

    def work():
        try:
            barrier.wait()
            tasks.deliver_notification(row.pk)
        finally:
            connection.close()

    threads = [threading.Thread(target=work) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)

    assert len(push.sent) == 1
