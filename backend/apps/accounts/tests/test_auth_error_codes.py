"""Codes 401 des endpoints protégés (BE-013-a) : absent = `not_authenticated`, tout jeton refusé
(expiré, révoqué, forgé, mal typé) = `invalid_token`, même message neutre (aucune cause révélée)."""

from datetime import timedelta

import pytest
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from apps.accounts.models import Device

from .session_helpers import DEVICES_URL, bearer, list_devices, login, logout

pytestmark = pytest.mark.django_db

INVALID = {
    "code": "invalid_token",
    "message": "Session invalide ou expirée. Reconnectez-vous.",
    "details": {},
}
CAUSES = ("révoq", "revoqu", "forg", "signature", "désactiv", "appareil", "claim")


def _assert_neutral(response):
    assert response.status_code == 401
    assert response.json() == INVALID
    assert not any(word in response.json()["message"].lower() for word in CAUSES)


def test_missing_header_is_not_authenticated(api_client):
    response = api_client.get(DEVICES_URL)
    assert response.status_code == 401
    body = response.json()
    assert body["code"] == "not_authenticated"
    assert set(body) == {"code", "message", "details"}
    assert body["details"] == {}


def test_non_bearer_scheme_is_not_authenticated(api_client):
    response = api_client.get(DEVICES_URL, HTTP_AUTHORIZATION="Basic abc")
    assert response.status_code == 401
    assert response.json()["code"] == "not_authenticated"


def test_expired_access_is_invalid_token(api_client, sms_outbox):
    tokens = login(api_client, sms_outbox)
    access = AccessToken(tokens["access"])
    access.set_exp(lifetime=-timedelta(minutes=1))
    _assert_neutral(list_devices(api_client, str(access)))


def test_revoked_access_is_invalid_token(api_client, sms_outbox):
    tokens = login(api_client, sms_outbox)
    logout(api_client, tokens["access"])
    assert Device.objects.get().is_revoked
    _assert_neutral(list_devices(api_client, tokens["access"]))


def test_forged_access_is_invalid_token(api_client):
    _assert_neutral(api_client.get(DEVICES_URL, **bearer("garbage.token.value")))


def test_access_signed_with_another_key_is_invalid_token(api_client, sms_outbox):
    tokens = login(api_client, sms_outbox)
    forged = AccessToken(tokens["access"])
    head, payload, _ = str(forged).split(".")
    _assert_neutral(api_client.get(DEVICES_URL, **bearer(f"{head}.{payload}.AAAA")))


def test_refresh_token_used_as_access_is_invalid_token(api_client, sms_outbox):
    tokens = login(api_client, sms_outbox)
    assert RefreshToken(tokens["refresh"])
    _assert_neutral(list_devices(api_client, tokens["refresh"]))


def test_all_refused_tokens_share_the_same_body(api_client, sms_outbox):
    tokens = login(api_client, sms_outbox)
    expired = AccessToken(tokens["access"])
    expired.set_exp(lifetime=-timedelta(minutes=1))
    logout(api_client, tokens["access"])
    bodies = {
        list_devices(api_client, token).content
        for token in (str(expired), tokens["access"], "garbage", tokens["refresh"])
    }
    assert len(bodies) == 1


def test_refresh_and_access_share_code_and_message():
    from apps.accounts import authentication, errors

    assert errors.InvalidTokenError.code == authentication.SESSION_INVALID_CODE
    assert errors.InvalidTokenError.message == authentication.SESSION_INVALID_MESSAGE
