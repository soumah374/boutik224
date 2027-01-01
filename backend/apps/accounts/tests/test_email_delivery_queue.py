"""Les e-mails n'empruntent pas la file des SMS, et l'ancienne adresse ne reste pas (BE-014-a)."""

from datetime import timedelta
from pathlib import Path
from unittest import mock

import pytest
import yaml
from django.conf import settings
from django.utils import timezone

from apps.accounts import email_notices, tasks
from apps.accounts.models import EmailChange
from apps.core.mailer import EmailTemporaryError, InMemoryEmailSender

from .email_helpers import EMAIL, confirmation, give_email, member, sign_in, start_link

pytestmark = pytest.mark.django_db


def queue_of(task) -> str:
    route = settings.CELERY_TASK_ROUTES.get(task.name, {})
    return route.get("queue", settings.CELERY_TASK_DEFAULT_QUEUE)


def test_every_smtp_task_has_its_own_queue():
    for task in (
        tasks.send_otp_email,
        tasks.send_account_email,
        tasks.send_previous_address_notice,
    ):
        assert queue_of(task) == "emails", task.name
    for task in (tasks.send_otp_sms, tasks.dispatch_otp, tasks.send_account_code):
        assert queue_of(task) == "default", task.name


def test_a_separate_worker_consumes_the_email_queue():
    services = yaml.safe_load((Path(settings.BASE_DIR) / "compose.yaml").read_text())["services"]
    assert "-Q emails" in services["worker-emails"]["command"]
    assert "emails" not in services["worker"]["command"]
    assert "emails" in [queue.name for queue in settings.CELERY_TASK_QUEUES]


def test_account_mails_are_published_as_email_tasks(api_client):
    client = sign_in(api_client, give_email(member()))
    proof = confirmation(client)
    with (
        mock.patch.object(tasks.send_account_email, "apply_async") as mail,
        mock.patch.object(tasks.send_account_code, "apply_async") as sms,
    ):
        assert start_link(client, "nouvelle@example.org", proof).status_code == 202
    assert mail.called and not sms.called


def test_the_event_handler_never_talks_to_smtp():
    notice = EmailChange.objects.create(user=member(), kind="removed", previous_email=EMAIL)
    from apps.accounts import events

    with mock.patch.object(tasks.send_previous_address_notice, "apply_async") as published:
        events.notify_previous_address("evenement", {"notice_id": notice.pk})
    assert published.call_args.kwargs["args"] == [notice.pk]
    assert InMemoryEmailSender.sent == []


def test_a_failing_notice_is_retried_a_bounded_number_of_times(settings):
    settings.EVENT_HANDLER_BACKOFF_BASE = 0
    notice = EmailChange.objects.create(user=member(), kind="removed", previous_email=EMAIL)
    InMemoryEmailSender.failure = EmailTemporaryError("panne")
    with mock.patch.object(
        email_notices, "send_email", side_effect=EmailTemporaryError("panne")
    ) as send:
        tasks.send_previous_address_notice.apply(args=[notice.pk])
    assert send.call_count == settings.EVENT_HANDLER_MAX_ATTEMPTS
    assert EmailChange.objects.get().previous_email == EMAIL  # la purge s'en charge


def test_old_addresses_are_erased_after_seven_days_whatever_happened():
    user = member()
    old, recent = (
        EmailChange.objects.create(
            user=user, kind="removed", previous_email=EMAIL, created_at=timezone.now() - age
        )
        for age in (timedelta(days=7, minutes=1), timedelta(days=6, hours=23))
    )
    assert tasks.purge_previous_email_addresses.apply().get() == 1
    old.refresh_from_db()
    recent.refresh_from_db()
    assert (old.previous_email, recent.previous_email) == (None, EMAIL)


def test_the_purge_is_scheduled_every_day():
    scheduled = [entry["task"] for entry in settings.CELERY_BEAT_SCHEDULE.values()]
    assert tasks.purge_previous_email_addresses.name in scheduled


@pytest.mark.parametrize("link", [False, True])
def test_a_retried_account_mail_counts_once(settings, link):
    from apps.accounts import email_quota

    settings.EMAIL_ADDRESS_DAILY_LIMIT = settings.EMAIL_LINK_ADDRESS_DAILY_LIMIT = 1
    assert email_quota.allow_account(EMAIL, "ip", "message-1", link=link)
    assert email_quota.allow_account(EMAIL, "ip", "message-1", link=link)
    assert not email_quota.allow_account(EMAIL, "ip", "message-2", link=link)
