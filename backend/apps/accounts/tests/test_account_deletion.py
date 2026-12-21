"""Suppression du compte : DELETE /me, anonymisation (BE-015)."""

import pytest
from django.db import connection

from apps.accounts import services
from apps.accounts.models import Device, User
from apps.core.crypto import blind_index
from apps.core.models import OutboxEvent

from .otp_helpers import DEVICE, OTHER_DEVICE, OTHER_PHONE, PHONE, request_otp, stored_entry
from .session_helpers import bearer, login, refresh

pytestmark = pytest.mark.django_db

ME_URL = "/api/v1/me/"


def delete_me(client, access):
    return client.delete(ME_URL, **bearer(access))


def raw_row(pk):
    with connection.cursor() as cursor:
        cursor.execute("SELECT phone, phone_hash, full_name FROM accounts_user WHERE id = %s", [pk])
        return cursor.fetchone()


def named_user(api_client, sms_outbox, **kwargs):
    tokens = login(api_client, sms_outbox, **kwargs)
    api_client.patch(
        "/api/v1/me/", {"full_name": "Mariama Diallo"}, format="json", **bearer(tokens["access"])
    )
    api_client.patch(
        "/api/v1/me/consents/", {"marketing": True}, format="json", **bearer(tokens["access"])
    )
    return tokens


def test_delete_returns_204_and_erases_phone_and_name(api_client, sms_outbox):
    tokens = named_user(api_client, sms_outbox)
    user_pk = User.objects.get().pk
    response = delete_me(api_client, tokens["access"])
    assert response.status_code == 204
    assert response.content == b""
    user = User.objects.get(pk=user_pk)  # la ligne est conservée (intégrité des données comptables)
    assert user.phone is None
    assert user.full_name == ""
    assert user.anonymized_at is not None
    assert user.is_active is False
    assert user.has_usable_password() is False
    assert user.marketing_consent is False
    assert user.phone_verified_at is None
    phone, phone_hash, full_name = raw_row(user_pk)
    assert phone is None
    assert full_name == ""
    assert phone_hash != blind_index(PHONE)


def test_delete_keeps_the_row_identity_role_and_join_date(api_client, sms_outbox):
    tokens = named_user(api_client, sms_outbox)
    before = User.objects.get()
    delete_me(api_client, tokens["access"])
    after = User.objects.get(pk=before.pk)
    assert after.role == before.role
    assert after.date_joined == before.date_joined


def test_delete_revokes_every_device_and_blanks_their_names(api_client, sms_outbox):
    a = login(api_client, sms_outbox, device_id=DEVICE, name="Tecno Spark de Mariama")
    b = login(api_client, sms_outbox, device_id=OTHER_DEVICE, name="Samsung A12")
    delete_me(api_client, a["access"])
    devices = Device.objects.all()
    assert devices.count() == 2
    assert all(d.is_revoked and d.refresh_jti == "" and d.name == "" for d in devices)
    assert refresh(api_client, a["refresh"]).status_code == 401
    assert refresh(api_client, b["refresh"]).status_code == 401


def test_existing_tokens_no_longer_give_access_after_deletion(api_client, sms_outbox):
    a = login(api_client, sms_outbox, device_id=DEVICE)
    b = login(api_client, sms_outbox, device_id=OTHER_DEVICE)
    delete_me(api_client, a["access"])
    for token in (a["access"], b["access"]):
        response = api_client.get(ME_URL, **bearer(token))
        assert response.status_code == 401
    assert delete_me(api_client, a["access"]).status_code == 401  # pas de double suppression


def test_the_old_phone_can_register_again_as_a_brand_new_account(api_client, sms_outbox):
    tokens = named_user(api_client, sms_outbox)
    old_pk = User.objects.get().pk
    delete_me(api_client, tokens["access"])
    new_tokens = login(api_client, sms_outbox)
    assert User.objects.count() == 2
    new_user = User.objects.get_by_natural_key(PHONE)
    assert new_user.pk != old_pk
    assert new_user.full_name == ""
    assert new_user.marketing_consent is False
    assert api_client.get(ME_URL, **bearer(new_tokens["access"])).status_code == 200


def test_two_anonymized_accounts_do_not_collide(api_client, sms_outbox):
    a = login(api_client, sms_outbox)
    delete_me(api_client, a["access"])
    b = login(api_client, sms_outbox)
    delete_me(api_client, b["access"])
    hashes = list(User.objects.values_list("phone_hash", flat=True))
    assert len(hashes) == len(set(hashes)) == 2


def test_other_users_are_untouched(api_client, sms_outbox):
    alice = named_user(api_client, sms_outbox)
    bob = named_user(api_client, sms_outbox, phone=OTHER_PHONE, device_id=OTHER_DEVICE)
    delete_me(api_client, alice["access"])
    other = User.objects.get_by_natural_key(OTHER_PHONE)
    assert other.full_name == "Mariama Diallo"
    assert other.is_active is True
    assert other.marketing_consent is True
    assert api_client.get(ME_URL, **bearer(bob["access"])).status_code == 200


def test_a_pending_otp_code_is_discarded(api_client, sms_outbox):
    tokens = login(api_client, sms_outbox)
    request_otp(api_client, ip="10.3.3.3")
    assert stored_entry()
    delete_me(api_client, tokens["access"])
    assert not stored_entry()


def test_deletion_publishes_an_outbox_event_without_personal_data(api_client, sms_outbox):
    tokens = named_user(api_client, sms_outbox)
    user_pk = User.objects.get().pk
    delete_me(api_client, tokens["access"])
    event = OutboxEvent.objects.get(event_type="account.anonymized")
    assert event.payload == {"user_id": user_pk}
    assert PHONE not in str(event.payload) and "Mariama" not in str(event.payload)


def test_anonymize_account_is_idempotent_at_service_level():
    user = User.objects.create_user(PHONE, full_name="Mariama")
    services.anonymize_account(user)
    first = User.objects.get(pk=user.pk)
    services.anonymize_account(user)
    second = User.objects.get(pk=user.pk)
    assert second.anonymized_at == first.anonymized_at
    assert second.phone_hash == first.phone_hash
    assert OutboxEvent.objects.filter(event_type="account.anonymized").count() == 1


def test_an_anonymized_user_cannot_log_in_by_otp_with_the_old_hash(api_client, sms_outbox):
    tokens = login(api_client, sms_outbox)
    delete_me(api_client, tokens["access"])
    assert User.objects.filter(phone_hash=blind_index(PHONE)).count() == 0


def test_anonymized_user_is_displayed_without_a_phone():
    user = User.objects.create_user(PHONE)
    services.anonymize_account(user)
    user.refresh_from_db()
    assert str(user) == ""
