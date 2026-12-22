"""Purge des traces de génération de code après la durée de conservation (BE-014-b)."""

import logging
from datetime import UTC, datetime, timedelta

import pytest
from celery import current_app
from django.conf import settings as django_settings
from django.core.exceptions import ImproperlyConfigured
from freezegun import freeze_time

from apps.accounts import services, tasks
from apps.accounts.models import AdminOtpIssue
from apps.core.crypto import blind_index

from .admin_otp_helpers import make_issuer

pytestmark = pytest.mark.django_db

NOW = datetime(2027, 3, 15, 12, 0, tzinfo=UTC)
ONE_MICROSECOND = timedelta(microseconds=1)


@pytest.fixture
def actor():
    return make_issuer()


def trace(actor, created_at, reason="motif"):
    return AdminOtpIssue.objects.create(
        actor=actor,
        created_at=created_at,
        recipient_hash=blind_index("+224622123456"),
        recipient_hint="**56",
        outcome=AdminOtpIssue.Outcome.GENERATED,
        reason=reason,
    )


def remaining():
    return set(AdminOtpIssue.objects.values_list("pk", flat=True))


def test_default_retention_is_twelve_months():
    assert django_settings.ADMIN_OTP_TRACE_RETENTION_MONTHS == 12


@freeze_time(NOW)
def test_exact_limit_is_kept_and_anything_older_is_deleted(actor):
    limit = datetime(2026, 3, 15, 12, 0, tzinfo=UTC)
    at_limit = trace(actor, limit)
    recent = trace(actor, limit + ONE_MICROSECOND)
    trace(actor, limit - ONE_MICROSECOND)

    assert services.purge_admin_otp_traces() == 1
    assert remaining() == {at_limit.pk, recent.pk}


@pytest.mark.parametrize(
    "now,limit",
    [
        (datetime(2028, 2, 29, 8, 0, tzinfo=UTC), datetime(2027, 2, 28, 8, 0, tzinfo=UTC)),
        (datetime(2029, 2, 28, 8, 0, tzinfo=UTC), datetime(2028, 2, 28, 8, 0, tzinfo=UTC)),
    ],
    ids=["29-fevrier", "apres-une-annee-bissextile"],
)
def test_months_are_calendar_months(actor, now, limit):
    kept = trace(actor, limit)
    trace(actor, limit - ONE_MICROSECOND)

    with freeze_time(now):
        services.purge_admin_otp_traces()

    assert remaining() == {kept.pk}


@freeze_time(NOW)
def test_retention_is_configurable(actor, settings):
    settings.ADMIN_OTP_TRACE_RETENTION_MONTHS = 1
    kept = trace(actor, datetime(2027, 2, 15, 12, 0, tzinfo=UTC))
    trace(actor, datetime(2027, 2, 15, 11, 59, tzinfo=UTC))

    services.purge_admin_otp_traces()

    assert remaining() == {kept.pk}


@pytest.mark.parametrize("months", [0, -1])
def test_a_retention_below_one_month_deletes_nothing(actor, settings, months):
    settings.ADMIN_OTP_TRACE_RETENTION_MONTHS = months
    old = trace(actor, datetime(2000, 1, 1, tzinfo=UTC))

    with pytest.raises(ImproperlyConfigured, match="ADMIN_OTP_TRACE_RETENTION_MONTHS"):
        services.purge_admin_otp_traces()
    with pytest.raises(ImproperlyConfigured):
        services.check_admin_otp_configuration()

    assert remaining() == {old.pk}


@freeze_time(NOW)
def test_purges_in_batches_and_can_be_replayed(actor, django_assert_max_num_queries):
    for _ in range(5):
        trace(actor, datetime(2025, 1, 1, tzinfo=UTC))
    recent = trace(actor, NOW)

    assert services.purge_admin_otp_traces(batch_size=2) == 5
    with django_assert_max_num_queries(3):
        assert services.purge_admin_otp_traces(batch_size=2) == 0

    assert remaining() == {recent.pk}


@freeze_time(NOW)
def test_task_logs_only_the_number_of_deleted_rows(actor, caplog):
    caplog.set_level(logging.DEBUG, logger="apps.accounts")
    trace(actor, datetime(2025, 1, 1, tzinfo=UTC), reason="motif confidentiel")

    assert tasks.purge_admin_otp_traces() == 1

    record = next(r for r in caplog.records if r.message == "admin_otp_traces_purged")
    assert record.count == 1
    logged = str(record.__dict__)
    assert "confidentiel" not in logged and blind_index("+224622123456") not in logged


def test_task_is_scheduled_daily():
    entry = django_settings.CELERY_BEAT_SCHEDULE["admin-otp-trace-purge"]

    assert entry["task"] == "apps.accounts.tasks.purge_admin_otp_traces"
    current_app.loader.import_default_modules()
    assert entry["task"] in current_app.tasks
    assert entry["schedule"].hour == {3} and entry["schedule"].minute == {0}


@freeze_time(NOW)
def test_purge_releases_the_protected_member(actor):
    trace(actor, datetime(2025, 1, 1, tzinfo=UTC))

    services.purge_admin_otp_traces()

    actor.delete()
