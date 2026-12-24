"""Déconnexion, liste et révocation des appareils, authentification des access (BE-013)."""

import pytest
from django.utils import timezone
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from apps.accounts.models import Device, User

from .otp_helpers import DEVICE, OTHER_DEVICE, OTHER_PHONE, PHONE
from .session_helpers import (
    DEVICES_URL,
    LOGOUT_URL,
    bearer,
    device_url,
    list_devices,
    login,
    logout,
    refresh,
    revoke_device,
)

pytestmark = pytest.mark.django_db

THIRD_DEVICE = "a3b1c2d4-5e6f-4a7b-8c9d-0e1f2a3b4c5d"


# ------------------------------------------------------------- déconnexion
def test_logout_revokes_the_current_device(api_client, sms_outbox):
    tokens = login(api_client, sms_outbox)
    response = logout(api_client, tokens["access"])
    assert response.status_code == 204
    assert response.content == b""
    device = Device.objects.get()
    assert device.is_revoked
    assert device.refresh_jti == ""
    assert refresh(api_client, tokens["refresh"]).status_code == 401


def test_logout_makes_the_access_token_unusable_at_once(api_client, sms_outbox):
    tokens = login(api_client, sms_outbox)
    logout(api_client, tokens["access"])
    response = list_devices(api_client, tokens["access"])
    assert response.status_code == 401
    assert response.json()["code"] == "invalid_token"


def test_logout_is_idempotent_on_the_device(api_client, sms_outbox):
    tokens = login(api_client, sms_outbox)
    assert logout(api_client, tokens["access"]).status_code == 204
    first_revoked_at = Device.objects.get().revoked_at
    # même access rejoué : refusé, l'appareil est déjà révoqué (401 = déjà déconnecté)
    assert logout(api_client, tokens["access"]).status_code == 401
    assert Device.objects.get().revoked_at == first_revoked_at


def test_logout_keeps_the_other_devices(api_client, sms_outbox):
    a = login(api_client, sms_outbox, device_id=DEVICE)
    b = login(api_client, sms_outbox, device_id=OTHER_DEVICE)
    logout(api_client, a["access"])
    assert refresh(api_client, b["refresh"]).status_code == 200


@pytest.mark.parametrize("header", [{}, bearer("garbage"), {"HTTP_AUTHORIZATION": "Basic abc"}])
def test_logout_requires_authentication(api_client, header):
    response = api_client.post(LOGOUT_URL, **header)
    assert response.status_code == 401
    expected = "invalid_token" if "garbage" in str(header) else "not_authenticated"
    assert response.json()["code"] == expected


def test_logout_refuses_a_refresh_token_as_credential(api_client, sms_outbox):
    tokens = login(api_client, sms_outbox)
    assert logout(api_client, tokens["refresh"]).status_code == 401
    assert not Device.objects.get().is_revoked


def test_logout_method_not_allowed(api_client, sms_outbox):
    tokens = login(api_client, sms_outbox)
    assert api_client.get(LOGOUT_URL, **bearer(tokens["access"])).status_code == 405


# --------------------------------------------------- authentification (access)
def test_access_of_a_revoked_device_is_refused_immediately(api_client, sms_outbox):
    tokens = login(api_client, sms_outbox)
    assert list_devices(api_client, tokens["access"]).status_code == 200
    Device.objects.get().revoke()
    assert list_devices(api_client, tokens["access"]).status_code == 401


def test_access_of_an_inactive_user_is_refused(api_client, sms_outbox):
    tokens = login(api_client, sms_outbox)
    User.objects.update(is_active=False)
    assert list_devices(api_client, tokens["access"]).status_code == 401


def test_access_without_device_claim_is_refused(api_client, sms_outbox):
    login(api_client, sms_outbox)
    user = User.objects.get()
    token = AccessToken.for_user(user)  # signé, valide, mais sans appareil
    assert list_devices(api_client, str(token)).status_code == 401


def test_access_with_the_device_of_another_user_is_refused(api_client, sms_outbox):
    login(api_client, sms_outbox)
    other = login(api_client, sms_outbox, phone=OTHER_PHONE, device_id=OTHER_DEVICE)
    token = AccessToken(other["access"])
    token["device"] = Device.objects.get(device_id=DEVICE).pk
    assert list_devices(api_client, str(token)).status_code == 401


def test_refresh_token_is_not_accepted_as_access(api_client, sms_outbox):
    tokens = login(api_client, sms_outbox)
    assert list_devices(api_client, tokens["refresh"]).status_code == 401


def test_authentication_costs_a_single_query(api_client, sms_outbox, django_assert_num_queries):
    tokens = login(api_client, sms_outbox)
    with django_assert_num_queries(2):  # authentification (appareil + utilisateur) + liste
        assert list_devices(api_client, tokens["access"]).status_code == 200


def test_missing_credentials_on_protected_endpoint_is_401(api_client):
    response = api_client.get(DEVICES_URL)
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"].startswith("Bearer")


@pytest.mark.parametrize(
    ("method", "url", "body"),
    [
        ("get", "/health/live/", None),
        ("get", "/api/v1/health/", None),
        ("post", "/api/v1/auth/otp/", {"phone": "622123456"}),
        (
            "post",
            "/api/v1/auth/verify/",
            {"phone": "622123456", "code": "123456", "device_id": DEVICE},
        ),
        ("post", "/api/v1/auth/refresh/", {"refresh": "garbage"}),
    ],
)
def test_public_endpoints_stay_public_even_with_a_bad_token(api_client, method, url, body):
    response = getattr(api_client, method)(url, body, format="json", **bearer("garbage"))
    assert response.status_code not in (403,)
    assert response.status_code != 404
    if url.endswith(("otp/", "verify/")):
        assert response.status_code in (202, 401, 429)
    elif "refresh" in url:
        assert response.status_code == 401
        assert response.json()["code"] == "invalid_token"
    else:
        assert response.status_code == 200


@pytest.mark.parametrize(
    "url", ["/api/v1/ref/communes/", "/api/v1/ref/categories/", "/api/v1/ref/trades/"]
)
def test_reference_lists_stay_public(api_client, url):
    assert api_client.get(url).status_code == 200
    assert api_client.get(url, **bearer("garbage")).status_code == 200


# ------------------------------------------------------------------ appareils
def test_devices_list_shape_and_current_flag(api_client, sms_outbox):
    a = login(api_client, sms_outbox, device_id=DEVICE, name="Tecno Spark")
    login(api_client, sms_outbox, device_id=OTHER_DEVICE, name="iPhone")
    response = list_devices(api_client, a["access"])
    assert response.status_code == 200
    results = response.json()["results"]
    assert len(results) == 2
    by_id = {r["id"]: r for r in results}
    assert set(by_id) == {DEVICE, OTHER_DEVICE}
    for item in results:
        fields = {"id", "name", "created_at", "last_login_at", "last_seen_at", "revoked"}
        assert set(item) == fields | {"is_current"}
        assert item["revoked"] is False
    assert by_id[DEVICE]["is_current"] is True
    assert by_id[DEVICE]["name"] == "Tecno Spark"
    assert by_id[OTHER_DEVICE]["is_current"] is False


def test_devices_list_never_exposes_tokens_or_jti(api_client, sms_outbox):
    a = login(api_client, sms_outbox)
    b = login(api_client, sms_outbox, device_id=OTHER_DEVICE)
    text = list_devices(api_client, a["access"]).content.decode()
    jtis = [d.refresh_jti for d in Device.objects.all()]
    secrets = [a["access"], a["refresh"], b["access"], b["refresh"], *jtis]
    assert all(s and s not in text for s in secrets)
    assert "jti" not in text
    assert PHONE not in text
    assert "+224" not in text


def test_devices_list_only_shows_own_devices(api_client, sms_outbox):
    a = login(api_client, sms_outbox)
    login(api_client, sms_outbox, phone=OTHER_PHONE, device_id=OTHER_DEVICE)
    results = list_devices(api_client, a["access"]).json()["results"]
    assert [r["id"] for r in results] == [DEVICE]


def test_devices_list_marks_revoked_ones(api_client, sms_outbox):
    a = login(api_client, sms_outbox, device_id=DEVICE)
    login(api_client, sms_outbox, device_id=OTHER_DEVICE)
    revoke_device(api_client, a["access"], OTHER_DEVICE)
    by_id = {r["id"]: r for r in list_devices(api_client, a["access"]).json()["results"]}
    assert by_id[OTHER_DEVICE]["revoked"] is True
    assert by_id[DEVICE]["revoked"] is False


def test_devices_list_is_cursor_paginated_without_n_plus_one(
    api_client, sms_outbox, django_assert_num_queries
):
    a = login(api_client, sms_outbox)
    user = User.objects.get()
    import uuid

    for _ in range(25):
        Device.objects.create(user=user, device_id=uuid.uuid4(), name="x")
    first = list_devices(api_client, a["access"]).json()
    assert len(first["results"]) == 20
    assert first["next"]
    assert "count" not in first
    next_page = api_client.get(first["next"], **bearer(a["access"])).json()
    assert len(next_page["results"]) == 6
    assert {r["id"] for r in first["results"]}.isdisjoint(r["id"] for r in next_page["results"])
    with django_assert_num_queries(2):
        list_devices(api_client, a["access"])


def test_devices_list_requires_authentication(api_client):
    assert api_client.get(DEVICES_URL).status_code == 401


def test_revoke_another_device_from_a_device(api_client, sms_outbox):
    a = login(api_client, sms_outbox, device_id=DEVICE)
    b = login(api_client, sms_outbox, device_id=OTHER_DEVICE)
    response = revoke_device(api_client, a["access"], OTHER_DEVICE)
    assert response.status_code == 204
    assert refresh(api_client, b["refresh"]).status_code == 401
    assert list_devices(api_client, b["access"]).status_code == 401
    # A continue de fonctionner
    assert list_devices(api_client, a["access"]).status_code == 200
    assert refresh(api_client, a["refresh"]).status_code == 200


def test_revoke_is_idempotent(api_client, sms_outbox):
    a = login(api_client, sms_outbox, device_id=DEVICE)
    login(api_client, sms_outbox, device_id=OTHER_DEVICE)
    assert revoke_device(api_client, a["access"], OTHER_DEVICE).status_code == 204
    revoked_at = Device.objects.get(device_id=OTHER_DEVICE).revoked_at
    assert revoke_device(api_client, a["access"], OTHER_DEVICE).status_code == 204
    assert Device.objects.get(device_id=OTHER_DEVICE).revoked_at == revoked_at


def test_revoking_the_current_device_acts_like_logout(api_client, sms_outbox):
    a = login(api_client, sms_outbox)
    assert revoke_device(api_client, a["access"], DEVICE).status_code == 204
    assert refresh(api_client, a["refresh"]).status_code == 401


def test_revoking_another_users_device_is_a_404(api_client, sms_outbox):
    a = login(api_client, sms_outbox, device_id=DEVICE)
    login(api_client, sms_outbox, phone=OTHER_PHONE, device_id=OTHER_DEVICE)
    victim = Device.objects.get(device_id=OTHER_DEVICE)
    response = revoke_device(api_client, a["access"], OTHER_DEVICE)
    assert response.status_code == 404
    assert response.json()["code"] == "not_found"
    victim.refresh_from_db()
    assert not victim.is_revoked
    # même réponse qu'un identifiant inexistant : pas de fuite d'existence
    unknown = revoke_device(api_client, a["access"], THIRD_DEVICE)
    assert unknown.status_code == 404
    assert unknown.json() == response.json()


def test_same_device_id_for_two_users_is_isolated(api_client, sms_outbox):
    a = login(api_client, sms_outbox, device_id=DEVICE)
    other = login(api_client, sms_outbox, phone=OTHER_PHONE, device_id=DEVICE)
    assert revoke_device(api_client, a["access"], DEVICE).status_code == 204
    assert list_devices(api_client, other["access"]).status_code == 200
    assert refresh(api_client, other["refresh"]).status_code == 200


@pytest.mark.parametrize("bad", ["not-a-uuid", "123", "0b6f3c1e"])
def test_malformed_device_id_is_a_404(api_client, sms_outbox, bad):
    a = login(api_client, sms_outbox)
    assert api_client.delete(f"{DEVICES_URL}{bad}/", **bearer(a["access"])).status_code == 404


def test_revoke_requires_authentication(api_client, sms_outbox):
    login(api_client, sms_outbox)
    assert api_client.delete(device_url(DEVICE)).status_code == 401
    assert not Device.objects.get().is_revoked


def test_device_detail_other_methods_not_allowed(api_client, sms_outbox):
    a = login(api_client, sms_outbox)
    assert api_client.get(device_url(DEVICE), **bearer(a["access"])).status_code == 405
    assert api_client.post(DEVICES_URL, **bearer(a["access"])).status_code == 405


def test_revoke_scenario_from_the_spec(api_client, sms_outbox):
    """Se connecter sur A et B, lister depuis A, révoquer B ; B ne rafraîchit plus."""
    a = login(api_client, sms_outbox, device_id=DEVICE, name="A")
    b = login(api_client, sms_outbox, device_id=OTHER_DEVICE, name="B")
    results = list_devices(api_client, a["access"]).json()["results"]
    assert {(r["name"], r["is_current"]) for r in results} == {("A", True), ("B", False)}
    assert revoke_device(api_client, a["access"], OTHER_DEVICE).status_code == 204
    assert refresh(api_client, b["refresh"]).status_code == 401
    assert Device.objects.get(device_id=OTHER_DEVICE).revoked_at <= timezone.now()
    assert RefreshToken(a["refresh"])["device"] == Device.objects.get(device_id=DEVICE).pk
