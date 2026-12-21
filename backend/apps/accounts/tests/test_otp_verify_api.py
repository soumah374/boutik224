"""POST /api/v1/auth/verify/ : code, expiration, essais, création de compte, appareils, quota."""

import uuid
from datetime import timedelta
from unittest import mock

import pytest
import redis
from django.contrib.auth import get_user_model
from freezegun import freeze_time
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from apps.accounts.models import Device
from apps.core.redis_client import get_redis

from .otp_helpers import (
    DEVICE,
    OTHER_DEVICE,
    PHONE,
    PHONE_VARIANTS,
    VERIFY_URL,
    comparable_headers,
    issue_code,
    stored_entry,
    verify_otp,
    wrong_code,
)

User = get_user_model()
pytestmark = pytest.mark.django_db

INVALID = {"code": "invalid_otp", "message": "Code invalide ou expiré.", "details": {}}


# ---------------------------------------------------------------- code correct


def test_correct_code_returns_tokens(api_client, sms_outbox):
    code = issue_code(api_client, sms_outbox)
    response = verify_otp(api_client, code)
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {
        "access",
        "refresh",
        "access_expires_in",
        "refresh_expires_in",
        "is_new_user",
    }
    assert body["access_expires_in"] == 900
    assert body["refresh_expires_in"] == 30 * 86400
    assert response.headers["Cache-Control"] == "no-store"


def test_access_token_is_a_valid_15_minute_jwt_for_the_user(api_client, sms_outbox):
    code = issue_code(api_client, sms_outbox)
    body = verify_otp(api_client, code).json()
    user = User.objects.get()
    access = AccessToken(body["access"])  # vérifie signature et expiration
    assert str(access["user_id"]) == str(user.pk)
    assert access["token_type"] == "access"
    assert access["exp"] - access["iat"] == 900
    assert access["device"] == Device.objects.get().pk


def test_refresh_token_is_30_days_and_bound_to_the_device(api_client, sms_outbox):
    code = issue_code(api_client, sms_outbox)
    body = verify_otp(api_client, code).json()
    refresh = RefreshToken(body["refresh"])
    device = Device.objects.get()
    assert refresh["exp"] - refresh["iat"] == 30 * 86400
    assert str(refresh["user_id"]) == str(User.objects.get().pk)
    assert refresh["device"] == device.pk
    assert device.refresh_jti == refresh["jti"]
    assert str(device.device_id) == DEVICE


def test_tokens_expire_on_schedule(api_client, sms_outbox):
    with freeze_time("2030-01-01 10:00:00") as clock:
        code = issue_code(api_client, sms_outbox)
        body = verify_otp(api_client, code).json()
        clock.tick(timedelta(minutes=14, seconds=59))
        AccessToken(body["access"])
        clock.tick(timedelta(seconds=2))
        with pytest.raises(Exception, match="expired|Token"):
            AccessToken(body["access"])
        RefreshToken(body["refresh"])  # le refresh dure 30 jours


def test_code_is_deleted_after_success_and_cannot_be_reused(api_client, sms_outbox):
    code = issue_code(api_client, sms_outbox)
    assert verify_otp(api_client, code).status_code == 200
    assert stored_entry() == {}
    reuse = verify_otp(api_client, code)
    assert reuse.status_code == 401
    assert reuse.json() == INVALID
    assert Device.objects.count() == 1


# ---------------------------------------------------------------- échecs


def test_wrong_code_is_401_and_counts_an_attempt(api_client, sms_outbox):
    code = issue_code(api_client, sms_outbox)
    response = verify_otp(api_client, wrong_code(code))
    assert response.status_code == 401
    assert response.json() == INVALID
    assert stored_entry()["attempts"] == "1"
    assert not User.objects.exists()


def test_code_still_valid_after_two_failures(api_client, sms_outbox):
    code = issue_code(api_client, sms_outbox)
    for _ in range(2):
        verify_otp(api_client, wrong_code(code))
    assert stored_entry()["attempts"] == "2"
    assert verify_otp(api_client, code).status_code == 200


def test_third_failure_invalidates_the_code(api_client, sms_outbox):
    code = issue_code(api_client, sms_outbox)
    for _ in range(3):
        assert verify_otp(api_client, wrong_code(code)).status_code == 401
    assert get_redis().keys("otp:code:*") == []
    after = verify_otp(api_client, code)  # même le bon code est refusé
    assert after.status_code == 401
    assert after.json() == INVALID
    assert not User.objects.exists()


def test_new_request_after_invalidation_gives_a_fresh_code(api_client, sms_outbox):
    code = issue_code(api_client, sms_outbox)
    for _ in range(3):
        verify_otp(api_client, wrong_code(code))
    fresh = issue_code(api_client, sms_outbox)
    assert stored_entry()["attempts"] == "0"
    assert verify_otp(api_client, fresh).status_code == 200


def test_max_attempts_is_configurable(api_client, sms_outbox, settings):
    settings.OTP_MAX_ATTEMPTS = 2
    code = issue_code(api_client, sms_outbox)
    verify_otp(api_client, wrong_code(code))
    verify_otp(api_client, wrong_code(code))
    assert verify_otp(api_client, code).status_code == 401


def test_expired_code_is_401(api_client, sms_outbox):
    with freeze_time("2030-01-01 10:00:00") as clock:
        code = issue_code(api_client, sms_outbox)
        clock.tick(timedelta(seconds=301))
        response = verify_otp(api_client, code)
    assert response.status_code == 401
    assert response.json() == INVALID
    assert not User.objects.exists()


def test_code_still_valid_just_before_expiry(api_client, sms_outbox):
    with freeze_time("2030-01-01 10:00:00") as clock:
        code = issue_code(api_client, sms_outbox)
        clock.tick(timedelta(seconds=299))
        assert verify_otp(api_client, code).status_code == 200


def _scenario_wrong(client, outbox):
    return verify_otp(client, wrong_code(issue_code(client, outbox)))


def _scenario_expired(client, outbox):
    with freeze_time("2030-01-01 10:00:00") as clock:
        code = issue_code(client, outbox)
        clock.tick(timedelta(seconds=400))
        return verify_otp(client, code)


def _scenario_invalidated(client, outbox):
    code = issue_code(client, outbox)
    for _ in range(3):
        verify_otp(client, wrong_code(code))
    return verify_otp(client, code)


def _scenario_never_requested(client, outbox):
    return verify_otp(client, "123456")


def _scenario_unknown_number(client, outbox):
    issue_code(client, outbox)  # un autre numéro a un code
    return verify_otp(client, "123456", phone="+224655000000")


def _scenario_code_of_another_number(client, outbox):
    code = issue_code(client, outbox, phone="+224622000001")
    return verify_otp(client, code, phone="+224622000002")


SCENARIOS = [
    _scenario_wrong,
    _scenario_expired,
    _scenario_invalidated,
    _scenario_never_requested,
    _scenario_unknown_number,
    _scenario_code_of_another_number,
]


def test_all_failures_are_indistinguishable(api_client, sms_outbox):
    results = []
    for scenario in SCENARIOS:
        get_redis().flushall()
        results.append(scenario(api_client, sms_outbox))
    assert {r.status_code for r in results} == {401}
    assert all(r.json() == INVALID for r in results)
    assert len({tuple(sorted(comparable_headers(r).items())) for r in results}) == 1


def test_failure_does_not_reveal_remaining_attempts(api_client, sms_outbox):
    code = issue_code(api_client, sms_outbox)
    first = verify_otp(api_client, wrong_code(code)).content
    second = verify_otp(api_client, wrong_code(code)).content
    assert first == second


# ---------------------------------------------------------------- compte


def test_first_success_creates_a_verified_client(api_client, sms_outbox):
    with freeze_time("2030-01-01 10:00:00"):
        body = verify_otp(api_client, issue_code(api_client, sms_outbox), "622 12 34 56").json()
        user = User.objects.get()
    assert body["is_new_user"] is True
    assert user.phone == PHONE
    assert user.role == User.Role.CLIENT
    assert user.language == "fr"
    assert user.is_active
    assert user.phone_verified_at is not None
    assert not user.has_usable_password()


def test_second_login_finds_the_same_user(api_client, sms_outbox):
    first = verify_otp(api_client, issue_code(api_client, sms_outbox)).json()
    second = verify_otp(api_client, issue_code(api_client, sms_outbox)).json()
    assert first["is_new_user"] is True
    assert second["is_new_user"] is False
    assert User.objects.count() == 1
    assert AccessToken(first["access"])["user_id"] == AccessToken(second["access"])["user_id"]


@pytest.mark.parametrize("variant", PHONE_VARIANTS)
def test_same_number_in_any_format_is_the_same_user(api_client, sms_outbox, variant):
    verify_otp(api_client, issue_code(api_client, sms_outbox, phone=PHONE))
    verify_otp(api_client, issue_code(api_client, sms_outbox, phone=variant), phone=variant)
    assert User.objects.count() == 1


def test_code_requested_with_one_format_is_verified_with_another(api_client, sms_outbox):
    code = issue_code(api_client, sms_outbox, phone="622 12 34 56")
    assert verify_otp(api_client, code, phone="+224622123456").status_code == 200


def test_existing_unverified_user_gets_verification_timestamp(api_client, sms_outbox):
    user = User.objects.create_user(PHONE)
    assert user.phone_verified_at is None
    with freeze_time("2030-01-01 10:00:00"):
        body = verify_otp(api_client, issue_code(api_client, sms_outbox)).json()
    user.refresh_from_db()
    assert body["is_new_user"] is False
    assert user.phone_verified_at.year == 2030


def test_already_verified_timestamp_is_kept(api_client, sms_outbox):
    user = User.objects.create_user(PHONE)
    with freeze_time("2029-06-01 08:00:00"):
        user.mark_phone_verified()
    with freeze_time("2030-01-01 10:00:00"):
        verify_otp(api_client, issue_code(api_client, sms_outbox))
    user.refresh_from_db()
    assert user.phone_verified_at.year == 2029


def test_existing_pro_keeps_role(api_client, sms_outbox):
    User.objects.create_user(PHONE, role=User.Role.PRO)
    verify_otp(api_client, issue_code(api_client, sms_outbox))
    assert User.objects.get().role == User.Role.PRO


def test_inactive_account_is_refused_with_403_after_proving_the_code(api_client, sms_outbox):
    User.objects.create_user(PHONE, is_active=False)
    code = issue_code(api_client, sms_outbox)
    response = verify_otp(api_client, code)
    assert response.status_code == 403
    assert response.json()["code"] == "account_disabled"
    assert "access" not in response.json()
    assert Device.objects.count() == 0
    assert stored_entry() == {}  # le code est consommé


@pytest.mark.parametrize("failure", ["phone_taken", "integrity"])
def test_user_creation_race_is_resolved_by_the_unique_constraint(api_client, sms_outbox, failure):
    """Le compte est créé par un autre processus entre la recherche et la création : pas de 500."""
    from django.db import IntegrityError

    from apps.accounts import services

    existing = User.objects.create_user(PHONE)
    real_get = User.objects.get
    calls = {"n": 0}

    def stale_get(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise User.DoesNotExist  # la première recherche ne le voit pas encore
        return real_get(*args, **kwargs)

    create = None if failure == "phone_taken" else mock.Mock(side_effect=IntegrityError("unique"))
    with mock.patch.object(services.User.objects, "get", side_effect=stale_get):
        if create:
            with mock.patch.object(services.User.objects, "create_user", create):
                response = verify_otp(api_client, issue_code(api_client, sms_outbox))
        else:
            response = verify_otp(api_client, issue_code(api_client, sms_outbox))
    assert response.status_code == 200
    assert response.json()["is_new_user"] is False
    assert User.objects.get().pk == existing.pk


# ---------------------------------------------------------------- appareils


def test_reconnecting_on_same_device_replaces_the_refresh_token(api_client, sms_outbox):
    first = verify_otp(api_client, issue_code(api_client, sms_outbox)).json()
    second = verify_otp(api_client, issue_code(api_client, sms_outbox)).json()
    assert Device.objects.count() == 1
    device = Device.objects.get()
    old_jti = RefreshToken(first["refresh"])["jti"]
    new_jti = RefreshToken(second["refresh"])["jti"]
    assert old_jti != new_jti
    assert device.refresh_jti == new_jti  # l'ancien refresh n'est plus celui de l'appareil


def test_two_devices_give_two_independent_registrations(api_client, sms_outbox):
    first = verify_otp(api_client, issue_code(api_client, sms_outbox)).json()
    second = verify_otp(
        api_client, issue_code(api_client, sms_outbox), device_id=OTHER_DEVICE
    ).json()
    assert Device.objects.count() == 2
    by_device = {str(d.device_id): d.refresh_jti for d in Device.objects.all()}
    assert by_device[DEVICE] == RefreshToken(first["refresh"])["jti"]
    assert by_device[OTHER_DEVICE] == RefreshToken(second["refresh"])["jti"]


def test_device_name_is_stored_and_last_seen_updated(api_client, sms_outbox):
    with freeze_time("2030-01-01 10:00:00"):
        verify_otp(
            api_client, issue_code(api_client, sms_outbox), body={"device_name": "  Tecno Spark  "}
        )
    device = Device.objects.get()
    assert device.name == "Tecno Spark"
    with freeze_time("2030-01-02 10:00:00"):
        verify_otp(api_client, issue_code(api_client, sms_outbox))
    device.refresh_from_db()
    assert device.last_seen_at.day == 2
    assert device.created_at.day == 1
    assert device.name == "Tecno Spark"  # nom absent : conservé


def test_revoked_device_is_reactivated_by_a_fresh_login(api_client, sms_outbox):
    verify_otp(api_client, issue_code(api_client, sms_outbox))
    device = Device.objects.get()
    device.revoke()
    device.refresh_from_db()
    assert device.is_revoked
    assert device.refresh_jti == ""
    body = verify_otp(api_client, issue_code(api_client, sms_outbox)).json()
    device.refresh_from_db()
    assert not device.is_revoked
    assert device.refresh_jti == RefreshToken(body["refresh"])["jti"]


def test_same_device_id_for_two_users_gives_two_rows(api_client, sms_outbox):
    verify_otp(api_client, issue_code(api_client, sms_outbox))
    other = "+224655111222"
    verify_otp(api_client, issue_code(api_client, sms_outbox, phone=other), phone=other)
    assert Device.objects.count() == 2
    assert {d.user.phone for d in Device.objects.select_related("user")} == {PHONE, other}


def test_device_unique_per_user_in_database():
    from django.db import IntegrityError, transaction

    user = User.objects.create_user(PHONE)
    Device.objects.create(user=user, device_id=uuid.UUID(DEVICE))
    with pytest.raises(IntegrityError), transaction.atomic():
        Device.objects.create(user=user, device_id=uuid.UUID(DEVICE))


def test_device_revoke_is_idempotent_and_erases_the_jti():
    user = User.objects.create_user(PHONE)
    device = Device.objects.create(user=user, device_id=uuid.UUID(DEVICE), refresh_jti="abc")
    device.revoke()
    first = device.revoked_at
    device.revoke()
    assert device.revoked_at == first
    assert device.refresh_jti == ""
    assert Device.objects.get().revoked_at == first


# ---------------------------------------------------------------- validation


BAD_CODES = ["12345", "1234567", "abcdef", "12 456", "１２３４５６", 123456, None, "", "12345\n"]


@pytest.mark.parametrize("bad_code", BAD_CODES)
def test_malformed_code_is_400_and_does_not_count_an_attempt(api_client, sms_outbox, bad_code):
    issue_code(api_client, sms_outbox)
    response = verify_otp(api_client, bad_code)
    assert response.status_code == 400
    assert response.json()["code"] == "validation_error"
    assert "code" in response.json()["details"]
    assert stored_entry()["attempts"] == "0"


@pytest.mark.parametrize("bad_phone", ["", "12", "abc", 622123456, None, "+33612345678", "6" * 60])
def test_invalid_phone_is_400_without_echo(api_client, bad_phone):
    response = verify_otp(api_client, "123456", phone=bad_phone)
    assert response.status_code == 400
    assert "phone" in response.json()["details"]
    assert "33612345678" not in response.content.decode()


@pytest.mark.parametrize(
    "bad_device", ["", "abc", "not-a-uuid", 12345, None, DEVICE + "0", "x" * 200, [DEVICE]]
)
def test_invalid_device_id_is_400(api_client, sms_outbox, bad_device):
    issue_code(api_client, sms_outbox)
    response = verify_otp(api_client, "123456", device_id=bad_device)
    assert response.status_code == 400
    assert "device_id" in response.json()["details"]
    assert stored_entry()["attempts"] == "0"


def test_device_id_is_normalized_to_lowercase(api_client, sms_outbox):
    verify_otp(api_client, issue_code(api_client, sms_outbox), device_id=DEVICE.upper())
    verify_otp(api_client, issue_code(api_client, sms_outbox), device_id=DEVICE)
    assert Device.objects.count() == 1


@pytest.mark.parametrize("bad_name", ["x" * 101, 42, ["a"]])
def test_invalid_device_name_is_400(api_client, bad_name):
    response = verify_otp(api_client, "123456", body={"device_name": bad_name})
    assert response.status_code == 400
    assert "device_name" in response.json()["details"]


def test_missing_fields_are_400(api_client):
    response = api_client.post(VERIFY_URL, {}, format="json")
    assert response.status_code == 400
    assert set(response.json()["details"]) == {"phone", "code", "device_id"}


def test_malformed_json_is_400(api_client):
    response = api_client.post(VERIFY_URL, "{pas du json", content_type="application/json")
    assert response.status_code == 400
    assert response.json()["code"] == "parse_error"


def test_only_post_is_allowed(api_client):
    assert api_client.get(VERIFY_URL).status_code == 405


def test_public_endpoint_ignores_a_bad_authorization_header(api_client, sms_outbox):
    code = issue_code(api_client, sms_outbox)
    response = verify_otp(api_client, code, HTTP_AUTHORIZATION="Bearer garbage")
    assert response.status_code == 200


# ---------------------------------------------------------------- quota par IP


def test_default_verify_quota_settings(settings):
    assert settings.VERIFY_IP_LIMIT == 20
    assert settings.VERIFY_IP_WINDOW_SECONDS == 900


def test_ip_verify_quota_returns_429_with_retry_after(api_client, sms_outbox, settings):
    settings.VERIFY_IP_LIMIT = 3
    code = issue_code(api_client, sms_outbox)
    for _ in range(3):
        assert verify_otp(api_client, wrong_code(code)).status_code == 401
    response = verify_otp(api_client, wrong_code(code))
    assert response.status_code == 429
    assert response.json()["code"] == "rate_limited"
    assert 1 <= int(response.headers["Retry-After"]) <= 900


def test_rate_limited_request_does_not_consume_the_code(api_client, sms_outbox, settings):
    settings.VERIFY_IP_LIMIT = 1
    code = issue_code(api_client, sms_outbox)
    verify_otp(api_client, "123456" if code != "123456" else "654321")
    blocked = verify_otp(api_client, code)
    assert blocked.status_code == 429
    assert stored_entry()["attempts"] == "1"


def test_other_ip_is_not_limited_and_quota_resets(api_client, sms_outbox, settings):
    settings.VERIFY_IP_LIMIT = 1
    with freeze_time("2030-01-01 10:00:00") as clock:
        code = issue_code(api_client, sms_outbox)
        verify_otp(api_client, wrong_code(code), ip="10.9.9.9")
        assert verify_otp(api_client, wrong_code(code), ip="10.9.9.9").status_code == 429
        assert verify_otp(api_client, code, ip="10.9.9.8").status_code == 200
        clock.tick(timedelta(seconds=901))
        assert verify_otp(api_client, "123456", ip="10.9.9.9").status_code == 401


def test_invalid_requests_also_count_against_the_ip_quota(api_client, settings):
    settings.VERIFY_IP_LIMIT = 2
    for _ in range(2):
        assert verify_otp(api_client, "abc").status_code == 400
    assert verify_otp(api_client, "abc").status_code == 429


def test_verify_quota_is_independent_from_request_quota(api_client, sms_outbox, settings):
    settings.VERIFY_IP_LIMIT = 1
    code = issue_code(api_client, sms_outbox, ip="10.2.2.2")
    assert verify_otp(api_client, code, ip="10.2.2.2").status_code == 200


# ---------------------------------------------------------------- Redis indisponible


def test_redis_down_gives_503_fail_closed(api_client, sms_outbox):
    code = issue_code(api_client, sms_outbox)
    broken = mock.Mock()
    broken.pipeline.side_effect = redis.ConnectionError("down")
    with (
        mock.patch("apps.core.rate_limit.get_redis", return_value=broken),
        mock.patch("apps.accounts.otp.get_redis", return_value=broken),
    ):
        response = verify_otp(api_client, code)
    assert response.status_code == 503
    assert response.json()["code"] == "otp_unavailable"
    assert not User.objects.exists()


def test_redis_down_during_code_check_gives_503(api_client, sms_outbox):
    code = issue_code(api_client, sms_outbox)
    broken = mock.Mock()
    broken.pipeline.side_effect = redis.ConnectionError("down")
    with mock.patch("apps.accounts.otp.get_redis", return_value=broken):
        response = verify_otp(api_client, code)
    assert response.status_code == 503
    assert response.json()["code"] == "otp_unavailable"
    assert not User.objects.exists()
