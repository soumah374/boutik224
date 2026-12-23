"""POST /api/v1/auth/refresh/ : rotation, détection de réutilisation, refus, quota (BE-013)."""

import logging
from datetime import timedelta

import jwt
import pytest
from django.conf import settings
from django.utils import timezone
from freezegun import freeze_time
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from apps.accounts.models import Device, User

from .otp_helpers import DEVICE, OTHER_DEVICE, OTHER_PHONE
from .session_helpers import REFRESH_URL, bearer, list_devices, login, refresh

pytestmark = pytest.mark.django_db

INVALID_BODY = {
    "code": "invalid_token",
    "message": "Session invalide ou expirée. Reconnectez-vous.",
    "details": {},
}


@pytest.fixture
def no_grace(settings):
    """BE-013-b : sans délai de grâce, tout jeton remplacé est aussitôt une réutilisation."""
    settings.REFRESH_REUSE_GRACE_SECONDS = 0


def _device() -> Device:
    return Device.objects.get(device_id=DEVICE)


def _forged(key: str, **claims) -> str:
    device = _device()
    payload = {
        "token_type": "refresh",
        "exp": int((timezone.now() + timedelta(days=1)).timestamp()),
        "iat": int(timezone.now().timestamp()),
        "jti": "f" * 32,
        "user_id": str(device.user_id),
        "device": device.pk,
    }
    payload.update(claims)
    payload = {k: v for k, v in payload.items() if v is not None}
    return jwt.encode(payload, key, algorithm="HS256")


# ------------------------------------------------------------------ rotation
def test_valid_refresh_returns_a_new_pair(api_client, sms_outbox):
    first = login(api_client, sms_outbox)
    old_jti = _device().refresh_jti
    response = refresh(api_client, first["refresh"])
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"access", "refresh", "access_expires_in", "refresh_expires_in"}
    assert body["access_expires_in"] == 900
    assert body["refresh_expires_in"] == 30 * 86400
    assert response.headers["Cache-Control"] == "no-store"
    assert body["refresh"] != first["refresh"]
    new_refresh = RefreshToken(body["refresh"])
    assert str(new_refresh["jti"]) != old_jti
    assert new_refresh["device"] == _device().pk
    assert _device().refresh_jti == str(new_refresh["jti"])
    assert AccessToken(body["access"])["device"] == _device().pk


def test_new_access_token_is_valid(api_client, sms_outbox):
    first = login(api_client, sms_outbox)
    body = refresh(api_client, first["refresh"]).json()
    assert list_devices(api_client, body["access"]).status_code == 200


@pytest.mark.usefixtures("no_grace")
def test_old_refresh_is_refused_after_rotation(api_client, sms_outbox):
    first = login(api_client, sms_outbox)
    assert refresh(api_client, first["refresh"]).status_code == 200
    response = refresh(api_client, first["refresh"])
    assert response.status_code == 401
    assert response.json() == INVALID_BODY


def test_refresh_chain_keeps_working(api_client, sms_outbox):
    token = login(api_client, sms_outbox)["refresh"]
    for _ in range(4):
        response = refresh(api_client, token)
        assert response.status_code == 200
        token = response.json()["refresh"]
    assert not _device().is_revoked


def test_refresh_updates_last_seen_at(api_client, sms_outbox):
    with freeze_time("2030-01-01 10:00:00"):
        first = login(api_client, sms_outbox)
    with freeze_time("2030-01-01 10:10:00"):
        assert refresh(api_client, first["refresh"]).status_code == 200
    assert _device().last_seen_at.isoformat().startswith("2030-01-01T10:10:00")


def test_refresh_does_not_touch_other_devices(api_client, sms_outbox):
    a = login(api_client, sms_outbox, device_id=DEVICE)
    b = login(api_client, sms_outbox, device_id=OTHER_DEVICE)
    other_jti = Device.objects.get(device_id=OTHER_DEVICE).refresh_jti
    refresh(api_client, a["refresh"])
    assert Device.objects.get(device_id=OTHER_DEVICE).refresh_jti == other_jti
    assert refresh(api_client, b["refresh"]).status_code == 200


# ------------------------------------------------- réutilisation -> révocation
@pytest.mark.usefixtures("no_grace")
def test_reusing_a_refresh_revokes_the_session(api_client, sms_outbox):
    r1 = login(api_client, sms_outbox)["refresh"]
    second = refresh(api_client, r1)
    assert second.status_code == 200
    r2 = second.json()["refresh"]
    reuse = refresh(api_client, r1)
    assert reuse.status_code == 401
    assert reuse.json() == INVALID_BODY
    assert _device().is_revoked
    assert _device().refresh_jti == ""
    # le refresh légitime obtenu par rotation est refusé aussi, avec la même réponse
    legit = refresh(api_client, r2)
    assert legit.status_code == 401
    assert legit.json() == INVALID_BODY


@pytest.mark.usefixtures("no_grace")
def test_reuse_also_kills_the_access_token_of_the_family(api_client, sms_outbox):
    r1 = login(api_client, sms_outbox)["refresh"]
    new = refresh(api_client, r1).json()
    refresh(api_client, r1)  # réutilisation
    assert list_devices(api_client, new["access"]).status_code == 401


@pytest.mark.usefixtures("no_grace")
def test_reuse_only_revokes_the_family_not_other_devices(api_client, sms_outbox):
    a = login(api_client, sms_outbox, device_id=DEVICE)
    b = login(api_client, sms_outbox, device_id=OTHER_DEVICE)
    refresh(api_client, a["refresh"])
    refresh(api_client, a["refresh"])
    assert _device().is_revoked
    assert not Device.objects.get(device_id=OTHER_DEVICE).is_revoked
    assert refresh(api_client, b["refresh"]).status_code == 200


@pytest.mark.usefixtures("no_grace")
def test_reuse_is_logged_as_a_warning_without_token(api_client, sms_outbox, caplog):
    r1 = login(api_client, sms_outbox)["refresh"]
    r2 = refresh(api_client, r1).json()["refresh"]
    caplog.set_level(logging.DEBUG)
    refresh(api_client, r1)
    records = [r for r in caplog.records if r.getMessage() == "refresh_token_reuse_detected"]
    assert len(records) == 1
    record = records[0]
    assert record.levelno == logging.WARNING
    device = _device()
    assert record.device_pk == device.pk
    assert record.user_pk == device.user_id
    text = "\n".join(f"{r.getMessage()} {r.__dict__}" for r in caplog.records)
    for secret in (r1, r2, RefreshToken(r1)["jti"], str(DEVICE)):
        assert secret not in text


@pytest.mark.usefixtures("no_grace")
def test_reusing_an_already_revoked_session_is_a_plain_refusal(api_client, sms_outbox, caplog):
    r1 = login(api_client, sms_outbox)["refresh"]
    refresh(api_client, r1)
    refresh(api_client, r1)  # révoque
    caplog.set_level(logging.DEBUG)
    caplog.clear()
    assert refresh(api_client, r1).status_code == 401
    assert not [r for r in caplog.records if r.getMessage() == "refresh_token_reuse_detected"]


@pytest.mark.usefixtures("no_grace")
def test_relogin_on_a_revoked_device_gives_a_working_session(api_client, sms_outbox):
    r1 = login(api_client, sms_outbox)["refresh"]
    refresh(api_client, r1)
    refresh(api_client, r1)
    fresh = login(api_client, sms_outbox)
    assert refresh(api_client, fresh["refresh"]).status_code == 200


# ---------------------------------------- jetons forgés : 401 SANS révocation
def test_forged_tokens_are_refused_without_revoking(api_client, sms_outbox):
    login(api_client, sms_outbox)
    for key in ("another-key-another-key-another-key-1234", settings.SECRET_KEY):
        response = refresh(api_client, _forged(key))
        assert response.status_code == 401
        assert response.json() == INVALID_BODY
    device = _device()
    assert not device.is_revoked
    assert device.refresh_jti


def test_garbage_and_unsigned_tokens_do_not_revoke(api_client, sms_outbox):
    login(api_client, sms_outbox)
    unsigned = jwt.encode(
        {"token_type": "refresh", "jti": "x", "user_id": "1", "device": 1, "exp": 4102444800},
        key=None,
        algorithm="none",
    )
    for token in ("garbage", "a.b.c", unsigned, "eyJhbGciOiJIUzI1NiJ9.e30."):
        response = refresh(api_client, token)
        assert response.status_code == 401
        assert response.json() == INVALID_BODY
    assert not _device().is_revoked


def test_validly_signed_token_of_wrong_type_is_refused_without_revoking(api_client, sms_outbox):
    tokens = login(api_client, sms_outbox)
    response = refresh(api_client, tokens["access"])
    assert response.status_code == 401
    assert response.json() == INVALID_BODY
    assert not _device().is_revoked


def test_expired_refresh_is_refused_without_revoking(api_client, sms_outbox):
    with freeze_time("2030-01-01"):
        tokens = login(api_client, sms_outbox)
    with freeze_time("2030-02-01"):  # +31 jours
        response = refresh(api_client, tokens["refresh"])
    assert response.status_code == 401
    assert response.json() == INVALID_BODY
    assert not _device().is_revoked


def test_token_for_an_unknown_device_is_refused(api_client, sms_outbox):
    login(api_client, sms_outbox)
    response = refresh(api_client, _forged(settings.SIMPLE_JWT["SIGNING_KEY"], device=999999))
    assert response.status_code == 401
    assert response.json() == INVALID_BODY


def test_token_without_device_claim_or_jti_is_refused(api_client, sms_outbox):
    login(api_client, sms_outbox)
    key = settings.SIMPLE_JWT["SIGNING_KEY"]
    for claims in ({"device": None}, {"jti": None}, {"device": "abc"}, {"user_id": None}):
        response = refresh(api_client, _forged(key, **claims))
        assert response.status_code == 401
        assert response.json() == INVALID_BODY
    assert not _device().is_revoked


def test_token_of_another_user_cannot_touch_the_device(api_client, sms_outbox):
    """Jeton signé pour l'utilisateur B mais portant l'appareil de A : refusé, A intact."""
    login(api_client, sms_outbox)
    other = login(api_client, sms_outbox, phone=OTHER_PHONE, device_id=OTHER_DEVICE)
    victim_jti = _device().refresh_jti
    stolen_claim = RefreshToken(other["refresh"])
    stolen_claim["device"] = _device().pk
    response = refresh(api_client, str(stolen_claim))
    assert response.status_code == 401
    assert response.json() == INVALID_BODY
    assert not _device().is_revoked
    assert _device().refresh_jti == victim_jti


# ------------------------------------------------------- appareil / compte
def test_revoked_device_cannot_refresh(api_client, sms_outbox):
    tokens = login(api_client, sms_outbox)
    _device().revoke()
    response = refresh(api_client, tokens["refresh"])
    assert response.status_code == 401
    assert response.json() == INVALID_BODY


def test_inactive_user_cannot_refresh(api_client, sms_outbox):
    tokens = login(api_client, sms_outbox)
    User.objects.update(is_active=False)
    response = refresh(api_client, tokens["refresh"])
    assert response.status_code == 401
    assert response.json() == INVALID_BODY
    assert _device().refresh_jti  # pas une réutilisation : la session n'est pas touchée


def test_deleted_user_cannot_refresh(api_client, sms_outbox):
    tokens = login(api_client, sms_outbox)
    User.objects.all().delete()
    assert refresh(api_client, tokens["refresh"]).status_code == 401


# ------------------------------------------------------------- validation
@pytest.mark.parametrize(
    "body",
    [
        {},
        {"refresh": ""},
        {"refresh": None},
        {"refresh": 123},
        {"refresh": ["a"]},
        {"refresh": "x" * 5000},
    ],
)
def test_invalid_body_is_a_400(api_client, body):
    response = api_client.post(REFRESH_URL, body, format="json")
    assert response.status_code == 400
    assert response.json()["code"] == "validation_error"


def test_malformed_json_is_a_400(api_client):
    response = api_client.post(REFRESH_URL, "{", content_type="application/json")
    assert response.status_code == 400
    assert response.json()["code"] == "parse_error"


def test_get_is_not_allowed(api_client):
    assert api_client.get(REFRESH_URL).status_code == 405


def test_authorization_header_is_ignored_on_refresh(api_client, sms_outbox):
    tokens = login(api_client, sms_outbox)
    response = refresh(api_client, tokens["refresh"], **bearer("garbage"))
    assert response.status_code == 200


# ------------------------------------------------------------------ quota
def test_refresh_quota_per_ip(api_client, sms_outbox, settings):
    settings.REFRESH_IP_LIMIT = 3
    token = login(api_client, sms_outbox)["refresh"]
    for _ in range(3):
        token = refresh(api_client, token, ip="10.8.8.8").json()["refresh"]
    response = refresh(api_client, token, ip="10.8.8.8")
    assert response.status_code == 429
    assert response.json()["code"] == "rate_limited"
    assert int(response.headers["Retry-After"]) >= 1
    # une autre IP n'est pas touchée, et le jeton non consommé reste valide
    assert refresh(api_client, token, ip="10.8.8.9").status_code == 200


def test_invalid_requests_count_towards_the_quota(api_client, settings):
    settings.REFRESH_IP_LIMIT = 2
    for _ in range(2):
        assert refresh(api_client, "garbage", ip="10.8.8.8").status_code == 401
    assert refresh(api_client, "garbage", ip="10.8.8.8").status_code == 429


def test_quota_is_fail_open_when_redis_is_down(api_client, sms_outbox, caplog):
    from unittest import mock

    import redis

    token = login(api_client, sms_outbox)["refresh"]
    with mock.patch("apps.accounts.services.hit", side_effect=redis.ConnectionError("down")):
        response = refresh(api_client, token)
    assert response.status_code == 200
    assert any(r.getMessage() == "refresh_quota_unavailable" for r in caplog.records)
