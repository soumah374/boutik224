"""Mineurs de la seconde revue QA de BE-014-b : n1, n5 et n6 (BE-014-c)."""

from datetime import UTC, datetime, timedelta

import pytest
import redis
from django.apps import apps
from django.core.exceptions import ImproperlyConfigured
from django.db import DatabaseError
from freezegun import freeze_time

from apps.accounts import otp, services
from apps.accounts.errors import AdminOtpBusyError, OtpUnavailableError
from apps.accounts.models import AdminOtpIssue
from apps.core.crypto import blind_index
from apps.core.redis_client import get_redis

from .admin_otp_helpers import REASON, make_issuer
from .otp_helpers import PHONE, request_otp, verify_otp

pytestmark = pytest.mark.django_db

NUMBER_KEY = f"otp:admin:number:{blind_index(PHONE)}"


def issue(actor):
    return services.issue_admin_otp(actor, PHONE, REASON)


def failing(error):
    def fail(*args, **kwargs):
        raise error

    return fail


# ------------------------------------------------- n1 : réservation libérée après un échec
@pytest.mark.parametrize(
    "error,raised",
    [
        (redis.ConnectionError("down"), OtpUnavailableError),
        (DatabaseError("base"), DatabaseError),
    ],
    ids=["redis", "base"],
)
def test_a_failed_generation_releases_its_reservation(monkeypatch, error, raised):
    with monkeypatch.context() as patch:
        patch.setattr(otp, "store_code", failing(error))
        with pytest.raises(raised):
            issue(make_issuer())

    assert issue(make_issuer()).code


def test_a_failure_keeps_the_reservation_of_the_same_member_earlier_success(monkeypatch):
    member = make_issuer()
    issue(member)  # son code est encore en cours de transmission
    monkeypatch.setattr(otp, "generate_code", failing(DatabaseError("base")))
    with pytest.raises(DatabaseError):
        issue(member)

    with pytest.raises(AdminOtpBusyError):
        issue(make_issuer())


def test_a_failure_never_releases_the_reservation_of_another_member(monkeypatch):
    def reserved_by_another_then_fail():
        get_redis().set(NUMBER_KEY, "autre-membre", ex=60)  # la nôtre a expiré entre-temps
        raise DatabaseError("base")

    monkeypatch.setattr(otp, "generate_code", reserved_by_another_then_fail)
    with pytest.raises(DatabaseError):
        issue(make_issuer())

    assert get_redis().get(NUMBER_KEY) == "autre-membre"


def test_a_failing_release_does_not_hide_the_original_error(monkeypatch):
    def break_redis_then_fail():
        monkeypatch.setattr(
            services, "get_redis", failing(redis.ConnectionError("down"))
        )
        raise DatabaseError("base")

    monkeypatch.setattr(otp, "generate_code", break_redis_then_fail)

    with pytest.raises(DatabaseError):
        issue(make_issuer())


# ------------------------------------------------- n5 : tests manquants
def test_regenerating_extends_the_reservation():
    member = make_issuer()
    issue(member)
    get_redis().expire(NUMBER_KEY, 5)

    issue(member)

    assert get_redis().ttl(NUMBER_KEY) > 5


@pytest.mark.parametrize(
    "now,months,limit",
    [
        ((2027, 3, 29), 1, (2027, 2, 28)),
        ((2027, 3, 30), 1, (2027, 2, 28)),
        ((2027, 3, 31), 1, (2027, 2, 28)),
        ((2028, 3, 30), 1, (2028, 2, 29)),
        ((2027, 5, 31), 1, (2027, 4, 30)),
        ((2027, 12, 31), 3, (2027, 9, 30)),
    ],
)
def test_end_of_month_days_are_brought_back_to_the_last_day(settings, now, months, limit):
    settings.ADMIN_OTP_TRACE_RETENTION_MONTHS = months
    actor = make_issuer()
    cutoff = datetime(*limit, 12, tzinfo=UTC)
    kept, expired = (
        AdminOtpIssue.objects.create(
            actor=actor,
            created_at=created_at,
            recipient_hash=blind_index(PHONE),
            recipient_hint="**56",
            outcome=AdminOtpIssue.Outcome.GENERATED,
            reason="motif",
        )
        for created_at in (cutoff, cutoff - timedelta(microseconds=1))
    )

    with freeze_time(datetime(*now, 12, tzinfo=UTC)):
        assert services.purge_admin_otp_traces() == 1

    assert list(AdminOtpIssue.objects.values_list("pk", flat=True)) == [kept.pk]


def test_the_retention_is_checked_at_startup(settings):
    settings.ADMIN_OTP_TRACE_RETENTION_MONTHS = 0

    with pytest.raises(ImproperlyConfigured, match="ADMIN_OTP_TRACE_RETENTION_MONTHS"):
        apps.get_app_config("accounts").ready()


def test_a_failed_publication_only_discards_its_own_code(api_client, monkeypatch):
    phone_hash = blind_index(PHONE)

    def admin_generates_then_publication_fails(*args):
        otp.store_code(phone_hash, "424242", admin_issued=True)
        raise RuntimeError("broker")

    monkeypatch.setattr(services, "_enqueue_otp_sms", admin_generates_then_publication_fails)
    monkeypatch.setattr(otp, "generate_code", lambda: "111111")

    assert request_otp(api_client).status_code == 503
    assert verify_otp(api_client, "424242").status_code == 200


# ------------------------------------------------- n6 : durée démesurée
@pytest.mark.parametrize("months", [121, 100_000])
def test_an_excessive_retention_is_refused_at_startup(settings, months):
    settings.ADMIN_OTP_TRACE_RETENTION_MONTHS = months

    with pytest.raises(ImproperlyConfigured, match="entre 1 et 120"):
        apps.get_app_config("accounts").ready()


@pytest.mark.parametrize("months", [1, 120])
def test_the_bounds_of_the_retention_are_accepted(settings, months):
    settings.ADMIN_OTP_TRACE_RETENTION_MONTHS = months

    apps.get_app_config("accounts").ready()
    assert services.purge_admin_otp_traces() == 0
