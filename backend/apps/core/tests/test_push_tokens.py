"""BE-061 : enregistrement et retrait du jeton FCM de l'appareil connecté."""

import logging
import threading
from datetime import timedelta
from io import StringIO

import pytest
from django.core.management import CommandError, call_command
from django.db import connection
from django.utils import timezone

from apps.accounts import services as account_services
from apps.accounts.models import Device
from apps.core.crypto import blind_index
from apps.core.models import DeviceToken
from apps.core.notifications import selectors, services

from .notification_helpers import PUSH_URL, fcm_token, session

pytestmark = pytest.mark.django_db


def raw_column(pk: int) -> str:
    with connection.cursor() as cursor:
        cursor.execute("SELECT token FROM core_devicetoken WHERE id = %s", [pk])
        return cursor.fetchone()[0]


def test_registering_stores_the_token_encrypted_for_the_current_device():
    user, device, client = session()

    response = client.put(PUSH_URL, {"token": fcm_token()}, format="json")

    assert response.status_code == 204, response.content
    row = DeviceToken.objects.get()
    assert (row.user_id, row.device_pk, row.token) == (user.pk, device.pk, fcm_token())
    assert fcm_token() not in raw_column(row.pk)
    assert len(row.token_hash) == 64


def test_registering_again_replaces_the_token_of_the_device():
    _, _, client = session()
    client.put(PUSH_URL, {"token": fcm_token("a")}, format="json")
    client.put(PUSH_URL, {"token": fcm_token("a")}, format="json")

    client.put(PUSH_URL, {"token": fcm_token("b")}, format="json")

    assert [row.token for row in DeviceToken.objects.all()] == [fcm_token("b")]


def test_a_token_belongs_to_the_last_account_that_registers_it():
    _, _, first = session()
    second_user, second_device, second = session()
    first.put(PUSH_URL, {"token": fcm_token()}, format="json")

    second.put(PUSH_URL, {"token": fcm_token()}, format="json")

    row = DeviceToken.objects.get()
    assert (row.user_id, row.device_pk) == (second_user.pk, second_device.pk)


def test_the_number_of_tokens_per_account_is_bounded(settings):
    settings.PUSH_MAX_TOKENS_PER_USER = 2
    user, _, client = session()
    client.put(PUSH_URL, {"token": fcm_token("a")}, format="json")
    for label in "bc":
        session(user)[2].put(PUSH_URL, {"token": fcm_token(label)}, format="json")

    kept = {row.token for row in DeviceToken.objects.filter(user=user)}

    assert kept == {fcm_token("b"), fcm_token("c")}


@pytest.mark.parametrize("value", ["", "a b", "x" * 4097, "abc\ndef", None, 12])
def test_an_invalid_token_is_refused_without_being_echoed(value):
    _, _, client = session()

    response = client.put(PUSH_URL, {"token": value}, format="json")

    assert response.status_code == 400
    assert response.json()["code"] == "validation_error"
    assert not DeviceToken.objects.exists()


def test_authentication_is_required(api_client):
    assert api_client.put(PUSH_URL, {"token": fcm_token()}, format="json").status_code == 401
    assert api_client.delete(PUSH_URL).status_code == 401


def test_deleting_removes_only_the_token_of_the_current_device():
    user, _, client = session()
    client.put(PUSH_URL, {"token": fcm_token("a")}, format="json")
    session(user)[2].put(PUSH_URL, {"token": fcm_token("b")}, format="json")

    assert client.delete(PUSH_URL).status_code == 204
    assert client.delete(PUSH_URL).status_code == 204

    assert [row.token for row in DeviceToken.objects.all()] == [fcm_token("b")]


def test_logout_removes_the_token():
    _, _, client = session()
    client.put(PUSH_URL, {"token": fcm_token()}, format="json")

    assert client.post("/api/v1/auth/logout/").status_code == 204

    assert not DeviceToken.objects.exists()


def test_revoking_a_device_from_another_one_removes_its_token():
    user, device, client = session()
    client.put(PUSH_URL, {"token": fcm_token()}, format="json")

    account_services.revoke_user_device(user, str(device.device_id))

    assert not DeviceToken.objects.exists()


def test_reuse_of_a_refresh_token_revokes_the_device_and_its_token(settings):
    settings.REFRESH_REUSE_GRACE_SECONDS = 0
    user, device, client = session()
    client.put(PUSH_URL, {"token": fcm_token()}, format="json")
    stale = account_services.tokens.issue_tokens(user, device).refresh

    with pytest.raises(account_services.InvalidTokenError):
        account_services.refresh_session(stale)

    assert not DeviceToken.objects.exists()


def test_deleting_the_account_removes_its_tokens():
    user, _, client = session()
    client.put(PUSH_URL, {"token": fcm_token()}, format="json")

    assert client.delete("/api/v1/me/").status_code == 204

    assert not DeviceToken.objects.exists()


def test_registration_is_refused_for_a_session_revoked_in_the_meantime():
    user, device, _ = session()
    device.revoke()

    assert services.register_token(user.pk, device.pk, fcm_token()) is False
    assert not DeviceToken.objects.exists()


def test_selector_says_whether_the_account_has_a_usable_token(django_assert_num_queries):
    user, device, client = session()
    with django_assert_num_queries(1):
        assert selectors.has_push_token(user.pk) is False
    client.put(PUSH_URL, {"token": fcm_token()}, format="json")
    with django_assert_num_queries(1):
        assert selectors.has_push_token(user.pk) is True

    device.revoke()  # révocation faite hors des services : le jeton ne sert plus

    assert selectors.has_push_token(user.pk) is False


def test_the_token_never_reaches_the_logs(caplog):
    caplog.set_level(logging.DEBUG)
    _, _, client = session()

    client.put(PUSH_URL, {"token": fcm_token()}, format="json")
    client.delete(PUSH_URL)

    assert "APA91b" not in caplog.text


def test_key_rotation_covers_the_push_tokens(settings):
    _, _, client = session()
    client.put(PUSH_URL, {"token": fcm_token()}, format="json")
    before = raw_column(DeviceToken.objects.get().pk)
    settings.FIELD_ENCRYPTION_KEYS = settings.FIELD_ENCRYPTION_KEYS[::-1]

    call_command("rotate_encryption_keys", stdout=StringIO())

    row = DeviceToken.objects.get()
    assert raw_column(row.pk) != before
    assert row.token == fcm_token()


@pytest.mark.parametrize("age, usable", [(timedelta(days=29), True), (timedelta(days=31), False)])
def test_an_expired_session_receives_no_push(age, usable):
    user, device, client = session()
    client.put(PUSH_URL, {"token": fcm_token()}, format="json")
    Device.objects.filter(pk=device.pk).update(last_seen_at=timezone.now() - age)

    assert selectors.has_push_token(user.pk) is usable
    assert [t.token for t in selectors.usable_tokens(user.pk)] == ([fcm_token()] if usable else [])


def test_the_session_lifetime_is_the_refresh_token_lifetime(settings):
    settings.SIMPLE_JWT = {**settings.SIMPLE_JWT, "REFRESH_TOKEN_LIFETIME": timedelta(days=2)}
    user, device, client = session()
    client.put(PUSH_URL, {"token": fcm_token()}, format="json")
    Device.objects.filter(pk=device.pk).update(last_seen_at=timezone.now() - timedelta(days=3))

    assert selectors.has_push_token(user.pk) is False


def test_changing_the_blind_index_key_keeps_one_owner_per_token(settings):
    _, _, first = session()
    second_user, _, second = session()
    first.put(PUSH_URL, {"token": fcm_token()}, format="json")
    settings.BLIND_INDEX_KEY = "another-test-blind-index-key-0123456789"
    out = StringIO()

    call_command("rebuild_phone_hashes", stdout=out)
    second.put(PUSH_URL, {"token": fcm_token()}, format="json")

    assert "core.DeviceToken.token_hash - recalculées : 1" in out.getvalue()
    assert [t.user_id for t in DeviceToken.objects.all()] == [second_user.pk]


def test_a_simulated_rebuild_leaves_the_token_fingerprints(settings):
    _, _, client = session()
    client.put(PUSH_URL, {"token": fcm_token()}, format="json")
    before = DeviceToken.objects.get().token_hash
    settings.BLIND_INDEX_KEY = "another-test-blind-index-key-0123456789"

    call_command("rebuild_phone_hashes", "--dry-run", stdout=StringIO())

    assert DeviceToken.objects.get().token_hash == before


NEW_KEY = "another-test-blind-index-key-0123456789"


def _registered_on_both_sides_of_a_key_change(settings):
    """Même téléphone enregistré par deux comptes, la clé d'empreinte changeant entre les deux."""
    (old, old_device, _), (new, new_device, _) = session(), session()
    services.register_token(old.pk, old_device.pk, fcm_token())
    settings.BLIND_INDEX_KEY = NEW_KEY
    services.register_token(new.pk, new_device.pk, fcm_token())
    return old, new


def test_a_duplicate_made_before_the_rebuild_keeps_the_latest_owner(settings):
    _, new = _registered_on_both_sides_of_a_key_change(settings)

    call_command("rebuild_phone_hashes", stdout=StringIO())

    assert [t.user_id for t in DeviceToken.objects.all()] == [new.pk]


def test_the_row_to_rebuild_wins_when_it_is_the_latest(settings):
    """Retour arrière de la clé sur une partie des serveurs : l'ancienne empreinte est récente."""
    old, _ = _registered_on_both_sides_of_a_key_change(settings)
    DeviceToken.objects.filter(user_id=old.pk).update(
        registered_at=timezone.now() + timedelta(minutes=1)
    )

    call_command("rebuild_phone_hashes", stdout=StringIO())

    row = DeviceToken.objects.get()
    assert (row.user_id, row.token_hash) == (old.pk, blind_index(fcm_token()))


def test_an_unreadable_token_does_not_stop_the_rebuild(settings):
    (_, broken, _), (user, device, _) = session(), session()
    services.register_token(broken.user_id, broken.pk, fcm_token("z"))
    services.register_token(user.pk, device.pk, fcm_token())
    with connection.cursor() as cursor:
        cursor.execute(
            "UPDATE core_devicetoken SET token = 'illisible' WHERE device_pk = %s", [broken.pk]
        )
    settings.BLIND_INDEX_KEY = NEW_KEY
    out = StringIO()

    with pytest.raises(CommandError, match="1 jeton"):
        call_command("rebuild_phone_hashes", stdout=out)

    assert "core.DeviceToken.token_hash - recalculées : 1 ; illisibles : 1" in out.getvalue()
    assert DeviceToken.objects.filter(token_hash=blind_index(fcm_token())).exists()


@pytest.mark.django_db(transaction=True)
def test_a_registration_during_the_rebuild_keeps_the_token(settings, monkeypatch):
    (old, old_device, _), (new, new_device, _) = session(), session()
    services.register_token(old.pk, old_device.pk, fcm_token())
    settings.BLIND_INDEX_KEY = NEW_KEY
    real, started = services._twin_of, []

    def register():
        try:
            services.register_token(new.pk, new_device.pk, fcm_token())
        finally:
            connection.close()

    def twin_then_registration(row, token_hash):
        found = real(row, token_hash)
        if not started:
            started.append(threading.Thread(target=register))
            started[0].start()
            started[0].join(timeout=10)
        return found

    monkeypatch.setattr(services, "_twin_of", twin_then_registration)

    services.rebuild_token_hashes(dry_run=False)

    assert [t.user_id for t in DeviceToken.objects.all()] == [new.pk]
