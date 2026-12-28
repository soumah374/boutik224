"""BE-061, revue QA (M1, M2, m2) : garanties du bail, du canal SMS et des verrous."""

import threading

import pytest
import responses
from django.db import connection, transaction
from django.utils import timezone

from apps.accounts import services as account_services
from apps.core.models import DeviceToken, Notification
from apps.core.notifications import delivery, fcm, handlers, services, tasks, templates

from .notification_helpers import fcm_token, session

pytestmark = pytest.mark.django_db
State = Notification.State


@pytest.fixture
def push(monkeypatch):
    """Faux FCM : `during` s'exécute pendant l'appel réseau."""

    class Fake:
        outcome = fcm.Outcome.SENT
        during = staticmethod(lambda: None)
        calls = 0

        def send(self, token, **kwargs):
            self.calls += 1
            self.during()
            return self.outcome

    fake = Fake()
    monkeypatch.setattr(fcm, "is_configured", lambda: True)
    monkeypatch.setattr(fcm, "send", fake.send)
    return fake


def template(monkeypatch, category=templates.SERVICE):
    made = templates.Template(
        name="test_guard",
        category=category,
        title="Essai",
        body=lambda context: "Essai.",
        sms_allowed=True,
    )
    monkeypatch.setitem(templates.TEMPLATES, made.name, made)
    return made.name


def pending(name="listing_expired", consent=False):
    user, device, _ = session()
    services.register_token(user.pk, device.pk, fcm_token())
    if consent:
        account_services.set_marketing_consent(user, True)
    services.notify(user.pk, name, {"count": 1} if name == "listing_expired" else {}, "k")
    return user, device, Notification.objects.get(user=user)


def test_consent_withdrawn_during_the_push_stops_the_sms(push, sms_outbox, monkeypatch):
    name = template(monkeypatch, templates.MARKETING)
    user, _, row = pending(name, consent=True)
    push.outcome = fcm.Outcome.REJECTED
    push.during = lambda: account_services.set_marketing_consent(user, False)

    tasks.deliver_notification(row.pk)

    row.refresh_from_db()
    assert sms_outbox == []
    assert (row.state, row.reason) == (State.SKIPPED, "no_consent")


class Crash(Exception):
    pass


def test_a_delivery_interrupted_after_the_sms_never_sends_it_again(push, sms_outbox, monkeypatch):
    name = template(monkeypatch)
    _, _, row = pending(name)
    push.outcome = fcm.Outcome.REJECTED
    real_send = delivery.send_sms

    def send_then_die(*args, **kwargs):
        real_send(*args, **kwargs)
        raise Crash

    monkeypatch.setattr(delivery, "send_sms", send_then_die)
    with pytest.raises(Crash):
        delivery.deliver(row.pk)
    Notification.objects.filter(pk=row.pk).update(next_attempt_at=timezone.now())

    tasks.resume_notifications()

    row.refresh_from_db()
    assert len(sms_outbox) == 1
    assert (row.state, row.reason) == (State.FAILED, "interrupted")


def taken_over(row, **values):
    """Le bail a expiré pendant l'appel : la reprise ou un autre worker a écrit la ligne."""
    return lambda: Notification.objects.filter(pk=row.pk).update(**values)


@pytest.mark.parametrize(
    "values", [{"attempts": 2}, {"state": State.FAILED, "reason": "interrupted"}]
)
def test_a_worker_that_lost_its_lease_writes_nothing(push, values):
    _, _, row = pending()
    push.during = taken_over(row, **values)

    tasks.deliver_notification(row.pk)

    row.refresh_from_db()
    assert row.state == values.get("state", State.SENDING)
    assert row.finished_at is None


def test_a_worker_that_lost_its_lease_sends_no_sms(push, sms_outbox, monkeypatch):
    _, _, row = pending(template(monkeypatch))
    push.outcome = fcm.Outcome.REJECTED
    push.during = taken_over(row, attempts=2)

    tasks.deliver_notification(row.pk)

    assert sms_outbox == []


def test_a_token_renewed_during_the_push_is_kept(push):
    user, device, row = pending()
    push.outcome = fcm.Outcome.INVALID_TOKEN
    push.during = lambda: services.register_token(user.pk, device.pk, fcm_token("z"))

    tasks.deliver_notification(row.pk)

    assert [token.token for token in DeviceToken.objects.all()] == [fcm_token("z")]


def test_the_replayed_account_deletion_erases_tokens_and_history():
    user, _, _ = pending()

    handlers.on_account_anonymized("evt", {"user_id": user.pk})

    assert not DeviceToken.objects.exists()
    assert not Notification.objects.exists()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("ending", ["logout", "account_deletion"])
def test_a_registration_waits_for_the_disconnection_in_progress(ending):
    user, device, _ = session()
    results = []

    def register():
        try:
            results.append(services.register_token(user.pk, device.pk, fcm_token()))
        finally:
            connection.close()

    thread = threading.Thread(target=register)
    with transaction.atomic():
        if ending == "logout":
            account_services.revoke_session(user, device.pk)
        else:
            account_services.anonymize_account(user)
        thread.start()
        thread.join(timeout=2)
        waited = thread.is_alive()
    thread.join(timeout=20)

    assert waited
    assert results == [False]
    assert not DeviceToken.objects.exists()


@responses.activate
def test_an_expired_access_token_is_renewed(settings):
    from freezegun import freeze_time

    from .test_fcm import PEM, SEND_URL, TOKEN_URL

    settings.FCM_PROJECT_ID, settings.FCM_CLIENT_EMAIL = "boutik-test", "p@boutik.test"
    settings.FCM_PRIVATE_KEY = PEM
    fcm.reset_access_token()
    responses.post(TOKEN_URL, json={"access_token": "a", "expires_in": 3600})
    responses.post(SEND_URL, json={})
    message = {"title": "T", "body": "B", "data": {}, "key": "k"}

    with freeze_time() as clock:
        fcm.send("jeton", **message)
        clock.tick(3600)
        fcm.send("jeton", **message)

    assert [call.request.url for call in responses.calls].count(TOKEN_URL) == 2
    fcm.reset_access_token()
