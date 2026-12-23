"""Délai de grâce au renouvellement de session (BE-013-b).

Le DERNIER jeton remplacé reste accepté `REFRESH_REUSE_GRACE_SECONDS` secondes après la rotation :
le rejeu renvoie le jeton courant, sans nouvelle rotation. Toute autre réutilisation révoque
l'appareil.
"""

import logging
from datetime import UTC, datetime, timedelta

import pytest
from django.apps import apps
from django.core.exceptions import ImproperlyConfigured
from freezegun import freeze_time
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from apps.accounts import services
from apps.accounts.models import Device, User

from .otp_helpers import DEVICE, OTHER_DEVICE, PHONE
from .session_helpers import list_devices, login, logout, refresh, revoke_device

pytestmark = pytest.mark.django_db

T0 = datetime(2030, 1, 1, 10, 0, 0, 250000, tzinfo=UTC)
GRACE_DEFAULT = 60
REPLAY_EVENT = "refresh_token_replay_accepted"
REUSE_EVENT = "refresh_token_reuse_detected"


def at(seconds: float):
    return freeze_time(T0 + timedelta(seconds=seconds))


def _device(device_id: str = DEVICE) -> Device:
    return Device.objects.get(device_id=device_id)


def _rotated(client, sms_outbox) -> tuple[str, dict]:
    """Connexion puis rotation à T0 ; renvoie (ancien refresh R1, réponse contenant R2)."""
    # connexion bien avant : PyJWT refuse un jeton dont `iat` est dans le futur (tests d'horloge)
    with at(-7200):
        r1 = login(client, sms_outbox)["refresh"]
    with at(0):
        response = refresh(client, r1)
    assert response.status_code == 200
    return r1, response.json()


# ---------------------------------------------------------------- rejeu accepté
def test_replay_within_the_delay_returns_the_current_token(api_client, sms_outbox):
    r1, second = _rotated(api_client, sms_outbox)
    jti = _device().refresh_jti
    with at(30):
        response = refresh(api_client, r1)
        assert response.status_code == 200
        body = response.json()
        assert set(body) == {"access", "refresh", "access_expires_in", "refresh_expires_in"}
        assert response.headers["Cache-Control"] == "no-store"
        # même jeton courant, au caractère près : même `jti`, même expiration
        assert body["refresh"] == second["refresh"]
        assert body["refresh_expires_in"] == 30 * 86400 - 30
        assert body["access_expires_in"] == 900
        assert list_devices(api_client, body["access"]).status_code == 200
    device = _device()
    assert not device.is_revoked
    assert device.refresh_jti == jti
    assert device.last_seen_at == T0 + timedelta(seconds=30)


def test_the_access_token_of_a_replay_is_issued_at_the_replay(api_client, sms_outbox):
    """Sans cela, l'access reprendrait l'`iat` du refresh reconstruit, donc de la rotation."""
    r1, _ = _rotated(api_client, sms_outbox)
    with at(30):
        body = refresh(api_client, r1).json()
    claims = AccessToken(body["access"], verify=False)
    assert claims["iat"] == int((T0 + timedelta(seconds=30)).timestamp())
    assert claims["exp"] - claims["iat"] == body["access_expires_in"] == 900


def test_replay_extends_neither_the_window_nor_the_expiry(api_client, sms_outbox):
    r1, second = _rotated(api_client, sms_outbox)
    exp = RefreshToken(second["refresh"], verify=False)["exp"]
    for seconds in (20, 40, 59):
        with at(seconds):
            response = refresh(api_client, r1)
            assert response.status_code == 200
            assert RefreshToken(response.json()["refresh"])["exp"] == exp
    assert _device().refresh_rotated_at == T0
    with at(61):
        assert refresh(api_client, r1).status_code == 401
    assert _device().is_revoked


@pytest.mark.parametrize("grace", [1, 30, GRACE_DEFAULT])
def test_replay_just_before_the_end_of_the_delay_is_accepted(
    api_client, sms_outbox, settings, grace
):
    settings.REFRESH_REUSE_GRACE_SECONDS = grace
    r1, _ = _rotated(api_client, sms_outbox)
    with at(grace - 0.000001):
        assert refresh(api_client, r1).status_code == 200
    assert not _device().is_revoked


@pytest.mark.parametrize("grace", [1, 30, GRACE_DEFAULT])
def test_replay_at_the_end_of_the_delay_revokes(api_client, sms_outbox, settings, grace):
    settings.REFRESH_REUSE_GRACE_SECONDS = grace
    r1, second = _rotated(api_client, sms_outbox)
    with at(grace):
        response = refresh(api_client, r1)
        assert response.status_code == 401
        assert response.json()["code"] == "invalid_token"
        assert refresh(api_client, second["refresh"]).status_code == 401
    assert _device().is_revoked


def test_zero_disables_the_delay_even_at_the_instant_of_rotation(api_client, sms_outbox, settings):
    settings.REFRESH_REUSE_GRACE_SECONDS = 0
    r1, _ = _rotated(api_client, sms_outbox)
    with at(0):
        assert refresh(api_client, r1).status_code == 401
    assert _device().is_revoked


def test_current_token_still_rotates_after_a_replay(api_client, sms_outbox):
    r1, second = _rotated(api_client, sms_outbox)
    with at(10):
        refresh(api_client, r1)
        third = refresh(api_client, second["refresh"])
    assert third.status_code == 200
    assert third.json()["refresh"] != second["refresh"]
    assert not _device().is_revoked


@pytest.mark.parametrize(("skew", "status"), [(-1, 200), (-59, 200), (-60, 401), (-3600, 401)])
def test_server_clock_behind_the_rotation_instant(api_client, sms_outbox, skew, status):
    """Plusieurs serveurs : une horloge en retard ne doit pas élargir la fenêtre sans limite."""
    r1, _ = _rotated(api_client, sms_outbox)
    with at(skew):
        assert refresh(api_client, r1).status_code == status


# ----------------------------------------------------------- jetons plus anciens
def test_token_older_than_the_previous_one_revokes_even_within_the_delay(api_client, sms_outbox):
    r1, second = _rotated(api_client, sms_outbox)
    with at(5):
        third = refresh(api_client, second["refresh"])
        assert third.status_code == 200
        response = refresh(api_client, r1)
        assert response.status_code == 401
        assert refresh(api_client, third.json()["refresh"]).status_code == 401
    assert _device().is_revoked


# ------------------------- déconnexion, révocation, reconnexion, compte inactif
def _assert_no_previous(device: Device) -> None:
    assert device.previous_refresh_jti == ""
    assert device.rotated_refresh_jti == ""
    assert device.refresh_rotated_at is None


def test_logout_forgets_the_previous_token(api_client, sms_outbox):
    r1, second = _rotated(api_client, sms_outbox)
    with at(5):
        assert logout(api_client, second["access"]).status_code == 204
        assert refresh(api_client, r1).status_code == 401
    _assert_no_previous(_device())


def test_revocation_from_another_device_forgets_the_previous_token(api_client, sms_outbox):
    r1, _ = _rotated(api_client, sms_outbox)
    with at(5):
        other = login(api_client, sms_outbox, device_id=OTHER_DEVICE)
        assert revoke_device(api_client, other["access"], DEVICE).status_code == 204
        assert refresh(api_client, r1).status_code == 401
    _assert_no_previous(_device())


def test_relogin_forgets_the_previous_token(api_client, sms_outbox):
    r1, _ = _rotated(api_client, sms_outbox)
    with at(5):
        login(api_client, sms_outbox)
        _assert_no_previous(_device())
        assert refresh(api_client, r1).status_code == 401


def test_relogin_after_logout_does_not_revive_the_previous_token(api_client, sms_outbox):
    r1, second = _rotated(api_client, sms_outbox)
    with at(5):
        logout(api_client, second["access"])
        login(api_client, sms_outbox)
        assert refresh(api_client, r1).status_code == 401
    _assert_no_previous(_device())


def test_account_deletion_forgets_the_previous_token(api_client, sms_outbox):
    r1, _ = _rotated(api_client, sms_outbox)
    services.anonymize_account(User.objects.get())
    _assert_no_previous(Device.objects.get())
    with at(5):
        assert refresh(api_client, r1).status_code == 401


def test_inactive_account_accepts_no_previous_token(api_client, sms_outbox):
    r1, _ = _rotated(api_client, sms_outbox)
    User.objects.update(is_active=False)
    with at(5):
        response = refresh(api_client, r1)
    assert response.status_code == 401
    assert response.json()["code"] == "invalid_token"


# ---------------------------------------------------- déploiement progressif
def test_rotation_by_the_previous_release_invalidates_the_previous_token(api_client, sms_outbox):
    """L'ancien code remplace `refresh_jti` sans connaître les nouvelles colonnes : le jeton
    d'avant ce remplacement a alors deux générations de retard et ne doit plus être accepté."""
    r1, _ = _rotated(api_client, sms_outbox)
    Device.objects.update(refresh_jti="a" * 32)
    with at(5):
        assert refresh(api_client, r1).status_code == 401
    assert _device().is_revoked


def test_device_without_rotation_history_behaves_as_before(api_client, sms_outbox):
    """Appareil existant avant la migration : colonnes vides, rotation puis rejeu normaux."""
    r1 = login(api_client, sms_outbox)["refresh"]
    _assert_no_previous(_device())
    assert refresh(api_client, r1).status_code == 200
    assert refresh(api_client, r1).status_code == 200


# ------------------------------------------------------------ journaux et base
def test_accepted_replay_is_logged_apart_without_secret(api_client, sms_outbox, caplog):
    r1, second = _rotated(api_client, sms_outbox)
    caplog.set_level(logging.DEBUG)
    caplog.clear()
    with at(5):
        refresh(api_client, r1)
    records = [r for r in caplog.records if r.getMessage() == REPLAY_EVENT]
    assert len(records) == 1
    device = _device()
    assert records[0].levelno == logging.INFO
    assert records[0].device_pk == device.pk
    assert records[0].user_pk == device.user_id
    assert not [r for r in caplog.records if r.getMessage() == REUSE_EVENT]
    text = "\n".join(f"{r.getMessage()} {r.__dict__}" for r in caplog.records)
    jtis = (device.refresh_jti, device.previous_refresh_jti)
    for secret in (r1, second["refresh"], *jtis, PHONE, str(DEVICE)):
        assert secret not in text


def test_a_normal_rotation_is_not_logged_as_a_replay(api_client, sms_outbox, caplog):
    caplog.set_level(logging.DEBUG)
    _rotated(api_client, sms_outbox)
    assert not [r for r in caplog.records if r.getMessage() == REPLAY_EVENT]


def test_no_token_is_stored(api_client, sms_outbox):
    r1, second = _rotated(api_client, sms_outbox)
    stored = str(Device.objects.values().get())
    for token in (r1, second["refresh"], second["access"]):
        assert token not in stored
        assert token.split(".")[2] not in stored


# ------------------------------------------------------------------ réglage
def test_default_delay_is_sixty_seconds(settings):
    assert settings.REFRESH_REUSE_GRACE_SECONDS == GRACE_DEFAULT


@pytest.mark.parametrize("value", [-1, 61, 120, 3600])
def test_delay_out_of_bounds_is_refused_at_startup(settings, value):
    settings.REFRESH_REUSE_GRACE_SECONDS = value
    with pytest.raises(ImproperlyConfigured, match="REFRESH_REUSE_GRACE_SECONDS"):
        apps.get_app_config("accounts").ready()


@pytest.mark.parametrize("value", [0, 1, 30, 60])
def test_delay_within_bounds_is_accepted(settings, value):
    settings.REFRESH_REUSE_GRACE_SECONDS = value
    apps.get_app_config("accounts").ready()
