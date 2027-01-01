"""Service de génération d'un code OTP par un membre du staff (BE-014-b)."""

import logging

import pytest
import redis
from django.core.exceptions import PermissionDenied
from django.utils import timezone

from apps.accounts import metrics, otp, services
from apps.accounts.errors import (
    AdminOtpRefusedError,
    InvalidPhoneError,
    OtpUnavailableError,
)
from apps.accounts.models import AdminOtpIssue, User
from apps.core.crypto import blind_index
from apps.core.exceptions import RateLimitedError
from apps.core.redis_client import get_redis
from apps.core.tests.log_helpers import records_text, without_noise

from .admin_otp_helpers import REASON, make_issuer, make_staff
from .factories import ModeratorFactory, UserFactory
from .otp_helpers import (
    PHONE,
    all_redis_content,
    expected_hash,
    request_otp,
    stored_entry,
    team_entry,
    team_key,
    verify_otp,
    wrong_code,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def issuer():
    return make_issuer()


def issue(actor, phone=PHONE, reason=REASON):
    return services.issue_admin_otp(actor, phone, reason)


# ---------------------------------------------------------------------------- nominal
def test_issues_a_code_hashed_like_an_sms_code(issuer, sms_outbox):
    issued = issue(issuer, "622 12 34 56")

    assert len(issued.code) == 6 and issued.code.isdigit()
    assert issued.phone == PHONE
    assert issued.ttl_seconds == 300
    entry = team_entry()
    assert entry["hash"] == expected_hash(PHONE, issued.code)
    assert entry["attempts"] == "0"
    assert 0 < get_redis().ttl(team_key()) <= 300
    assert sms_outbox == []


def test_code_is_accepted_by_the_verify_endpoint_for_a_new_number(api_client, issuer):
    issued = issue(issuer)

    response = verify_otp(api_client, issued.code)

    assert response.status_code == 200
    assert response.json()["is_new_user"] is True
    assert User.objects.get_by_natural_key(PHONE).is_phone_verified


def test_code_logs_an_existing_client_in_and_is_single_use(api_client, issuer):
    UserFactory(phone=PHONE)
    issued = issue(issuer)

    first = verify_otp(api_client, issued.code)
    second = verify_otp(api_client, issued.code)

    assert (first.status_code, first.json()["is_new_user"]) == (200, False)
    assert second.status_code == 401


def test_attempt_limit_applies_to_admin_codes(api_client, issuer):
    issued = issue(issuer)
    for _ in range(3):
        assert verify_otp(api_client, wrong_code(issued.code)).status_code == 401

    assert verify_otp(api_client, issued.code).status_code == 401


def test_a_new_code_replaces_the_previous_one(api_client, issuer, monkeypatch):
    codes = iter(["111111", "222222"])
    monkeypatch.setattr("apps.accounts.otp.generate_code", lambda: next(codes))
    issue(issuer)
    issue(issuer)

    assert verify_otp(api_client, "111111").status_code == 401
    assert verify_otp(api_client, "222222").status_code == 200


# ----------------------------------------------------------------------------- refus
@pytest.mark.parametrize(
    "factory_kwargs",
    [{"is_staff": True}, {"role": User.Role.MODERATOR}, {"is_superuser": True, "role": "admin"}],
)
def test_refuses_staff_accounts(issuer, factory_kwargs):
    UserFactory(phone=PHONE, **factory_kwargs)

    with pytest.raises(AdminOtpRefusedError):
        issue(issuer)

    assert team_entry() == {}
    assert AdminOtpIssue.objects.get().outcome == AdminOtpIssue.Outcome.REFUSED_STAFF


def test_refuses_a_superuser_without_staff_flag(issuer):
    user = UserFactory(phone=PHONE, role="admin", is_superuser=True)
    User.objects.filter(pk=user.pk).update(is_staff=False, role="client")

    with pytest.raises(AdminOtpRefusedError):
        issue(issuer)


def test_refuses_the_actor_own_number(issuer):
    with pytest.raises(AdminOtpRefusedError):
        issue(issuer, issuer.phone)


def test_refuses_disabled_accounts(issuer):
    user = UserFactory(phone=PHONE, is_active=False)

    with pytest.raises(AdminOtpRefusedError):
        issue(issuer)

    trace = AdminOtpIssue.objects.get()
    assert (trace.outcome, trace.account_id) == (AdminOtpIssue.Outcome.REFUSED_DISABLED, user.pk)


def test_refusal_keeps_a_previous_code_untouched(issuer, sms_outbox, api_client):
    UserFactory(phone=PHONE, is_staff=True)
    request_otp(api_client)
    before = stored_entry()

    with pytest.raises(AdminOtpRefusedError):
        issue(issuer)

    assert stored_entry() == before


@pytest.mark.parametrize("promotion", [{"is_staff": True}, {"is_superuser": True}])
def test_account_promoted_after_generation_cannot_use_the_code(api_client, issuer, promotion):
    user = UserFactory(phone=PHONE)
    issued = issue(issuer)
    User.objects.filter(pk=user.pk).update(**promotion)

    response = verify_otp(api_client, issued.code)

    assert response.status_code == 401
    assert response.json()["code"] == "invalid_otp"
    user.refresh_from_db()
    assert user.phone_verified_at is None and not user.devices.exists()


def test_account_created_as_staff_after_generation_cannot_use_the_code(api_client, issuer):
    issued = issue(issuer)
    ModeratorFactory(phone=PHONE)

    assert verify_otp(api_client, issued.code).status_code == 401


def test_staff_can_still_log_in_with_an_sms_code(api_client, sms_outbox):
    """Le refus ne vise que les codes générés depuis l'admin : parcours SMS inchangé."""
    ModeratorFactory(phone=PHONE)
    request_otp(api_client)
    code = sms_outbox[-1].message.split("est ")[1][:6]

    assert verify_otp(api_client, code).status_code == 200


def test_account_disabled_after_generation_is_refused_as_today(api_client, issuer):
    user = UserFactory(phone=PHONE)
    issued = issue(issuer)
    User.objects.filter(pk=user.pk).update(is_active=False)

    response = verify_otp(api_client, issued.code)

    assert (response.status_code, response.json()["code"]) == (403, "account_disabled")


# ------------------------------------------------------------------------ permission
@pytest.mark.parametrize(
    "actor_factory",
    [
        lambda: make_staff(),
        lambda: make_staff("view_adminotpissue"),
        lambda: make_issuer(is_active=False),
    ],
    ids=["staff-sans-permission", "lecture-seule", "membre-desactive"],
)
def test_service_requires_the_dedicated_permission(actor_factory):
    with pytest.raises(PermissionDenied):
        issue(actor_factory())

    assert team_entry() == {}
    assert not AdminOtpIssue.objects.exists()


def test_service_refuses_a_non_staff_holder_of_the_permission(issuer):
    User.objects.filter(pk=issuer.pk).update(is_staff=False)

    with pytest.raises(PermissionDenied):
        issue(User.objects.get(pk=issuer.pk))


# ------------------------------------------------------------------------ validation
def test_invalid_phone_is_rejected_without_trace(issuer):
    with pytest.raises(InvalidPhoneError):
        issue(issuer, "12")

    assert not AdminOtpIssue.objects.exists()


@pytest.mark.parametrize("reason", ["", "   "])
def test_reason_is_required(issuer, reason):
    with pytest.raises(ValueError):
        issue(issuer, reason=reason)

    assert team_entry() == {}


# ----------------------------------------------------------------------------- trace
def test_each_generation_is_traced_without_number_or_code(issuer):
    issued = issue(issuer)

    trace = AdminOtpIssue.objects.get()
    assert trace.actor == issuer
    assert trace.recipient_hash == blind_index(PHONE)
    assert trace.recipient_hint == "**56"
    assert trace.account_id is None
    assert trace.outcome == AdminOtpIssue.Outcome.GENERATED
    assert trace.reason == REASON
    assert (timezone.now() - trace.created_at).total_seconds() < 60
    stored = without_noise(str(AdminOtpIssue.objects.values().get()))
    assert issued.code not in stored and "622123456" not in stored


def test_trace_points_to_the_existing_account(issuer):
    user = UserFactory(phone=PHONE)
    issue(issuer)

    assert AdminOtpIssue.objects.get().account_id == user.pk


def test_phone_numbers_typed_in_the_reason_are_masked(issuer):
    issue(issuer, reason="Appel du 622 12 34 56, rappelé au +224622654321")

    reason = AdminOtpIssue.objects.get().reason
    assert "622" not in reason and "[PHONE]" in reason


def test_reason_is_truncated_to_the_column_size(issuer):
    issue(issuer, reason="a" * 500)

    assert len(AdminOtpIssue.objects.get().reason) == 200


def test_trace_survives_account_anonymization(issuer):
    user = UserFactory(phone=PHONE)
    issue(issuer)

    services.anonymize_account(user)

    trace = AdminOtpIssue.objects.get()
    assert (trace.account_id, trace.recipient_hash) == (user.pk, blind_index(PHONE))
    assert team_entry() == {}  # le code en attente est purgé avec le compte


def test_code_appears_neither_in_logs_nor_in_redis(issuer, caplog):
    caplog.set_level(logging.DEBUG)

    issued = issue(issuer)

    logged = records_text(caplog.records)
    assert issued.code not in logged and "622123456" not in logged
    assert issued.code not in all_redis_content()
    assert issued.code not in repr(issued)


# ---------------------------------------------------------------------------- quotas
def test_quota_per_staff_member(issuer, settings):
    settings.ADMIN_OTP_LIMIT = 2
    issue(issuer)
    issue(issuer, "622 00 00 01")

    with pytest.raises(RateLimitedError) as error:
        issue(issuer, "622 00 00 02")

    assert 0 < error.value.retry_after <= settings.ADMIN_OTP_WINDOW_SECONDS
    assert stored_entry("+224622000002") == {}
    last = AdminOtpIssue.objects.latest("pk")
    assert last.outcome == AdminOtpIssue.Outcome.REFUSED_QUOTA
    assert issue(make_issuer(), "622 00 00 02").code  # quota propre à chaque membre


def test_reaching_the_staff_quota_is_counted_under_its_own_scope(issuer, settings):
    settings.ADMIN_OTP_LIMIT = 1
    issue(issuer, "622 00 00 01")
    scope = metrics.QUOTA_REACHED.labels(scope="admin_otp")
    before = scope._value.get()

    with pytest.raises(RateLimitedError):
        issue(issuer, "622 00 00 02")

    assert scope._value.get() == before + 1


def test_refused_numbers_also_consume_the_staff_quota(issuer, settings):
    settings.ADMIN_OTP_LIMIT = 1
    UserFactory(phone=PHONE, is_staff=True)
    with pytest.raises(AdminOtpRefusedError):
        issue(issuer)

    with pytest.raises(RateLimitedError):
        issue(issuer, "622 00 00 01")


def test_not_blocked_by_the_phone_request_quota_and_does_not_reset_it(
    api_client, issuer, sms_outbox
):
    for _ in range(3):
        assert request_otp(api_client).status_code == 202
    assert request_otp(api_client).status_code == 429

    assert issue(issuer).code

    assert request_otp(api_client).status_code == 429


def test_redis_down_fails_closed_and_is_traced(issuer, monkeypatch):
    def broken(*args, **kwargs):
        raise redis.ConnectionError("down")

    monkeypatch.setattr(otp, "store_team_code", broken)

    with pytest.raises(OtpUnavailableError):
        issue(issuer)

    assert AdminOtpIssue.objects.get().outcome == AdminOtpIssue.Outcome.UNAVAILABLE


def test_quota_backend_down_fails_closed(issuer, monkeypatch):
    def broken(*args, **kwargs):
        raise redis.ConnectionError("down")

    monkeypatch.setattr("apps.accounts.services.hit", broken)

    with pytest.raises(OtpUnavailableError):
        issue(issuer)

    assert team_entry() == {}


@pytest.mark.parametrize(
    "written",
    [
        "622 123 456",
        "622-123-456",
        "622.123.456",
        "(622) 12 34 56",
        "6 22 12 34 56",
        "622  12  34  56",
        "62 21 23 456",
        "6221 23 456",
    ],
)
def test_reason_never_keeps_a_number_whatever_its_layout(issuer, written):
    issue(issuer, reason=f"Rappelé au {written}")

    assert AdminOtpIssue.objects.get().reason.endswith("[PHONE]")
