"""Profil : GET/PATCH /me, consentement marketing (BE-015)."""

import pytest

from apps.accounts.models import User

from .otp_helpers import OTHER_DEVICE, OTHER_PHONE, PHONE
from .session_helpers import bearer, login

pytestmark = pytest.mark.django_db

ME_URL = "/api/v1/me/"
CONSENTS_URL = "/api/v1/me/consents/"


def get_me(client, access):
    return client.get(ME_URL, **bearer(access))


def patch_me(client, access, body):
    return client.patch(ME_URL, body, format="json", **bearer(access))


def patch_consents(client, access, body):
    return client.patch(CONSENTS_URL, body, format="json", **bearer(access))


# ------------------------------------------------------------------ modèle
def test_marketing_consent_is_off_by_default_on_the_model():
    user = User.objects.create_user(PHONE)
    assert user.marketing_consent is False
    assert user.marketing_consent_at is None
    assert user.full_name == ""
    assert user.anonymized_at is None


def test_new_account_created_by_otp_has_no_marketing_consent(api_client, sms_outbox):
    tokens = login(api_client, sms_outbox)
    body = get_me(api_client, tokens["access"]).json()
    assert body["marketing_consent"] is False
    assert body["marketing_consent_at"] is None


# ------------------------------------------------------------------ GET /me
def test_get_me_returns_the_profile_without_the_clear_phone(api_client, sms_outbox):
    tokens = login(api_client, sms_outbox)
    response = get_me(api_client, tokens["access"])
    assert response.status_code == 200
    body = response.json()
    assert body["full_name"] == ""
    assert body["language"] == "fr"
    assert body["role"] == "client"
    assert body["phone_masked"].endswith("56")
    assert PHONE not in response.content.decode()
    assert "phone_hash" not in body


@pytest.mark.parametrize(
    "method,url",
    [
        ("get", ME_URL),
        ("patch", ME_URL),
        ("delete", ME_URL),
        ("get", CONSENTS_URL),
        ("patch", CONSENTS_URL),
    ],
)
def test_anonymous_access_is_refused(api_client, method, url):
    response = getattr(api_client, method)(url)
    assert response.status_code == 401
    assert response.json()["code"]


def test_consents_cannot_be_deleted(api_client, sms_outbox):
    tokens = login(api_client, sms_outbox)
    assert api_client.delete(CONSENTS_URL, **bearer(tokens["access"])).status_code == 405


def test_get_me_costs_no_query_beyond_authentication(
    api_client, sms_outbox, django_assert_num_queries
):
    tokens = login(api_client, sms_outbox)
    with django_assert_num_queries(1):
        assert get_me(api_client, tokens["access"]).status_code == 200


# ------------------------------------------------------------------ PATCH /me
def test_patch_name_only_keeps_the_language(api_client, sms_outbox):
    tokens = login(api_client, sms_outbox)
    response = patch_me(api_client, tokens["access"], {"full_name": "Mariama Diallo"})
    assert response.status_code == 200
    assert response.json()["full_name"] == "Mariama Diallo"
    user = User.objects.get()
    assert user.full_name == "Mariama Diallo"
    assert user.language == "fr"


def test_patch_language_only_keeps_the_name(api_client, sms_outbox):
    tokens = login(api_client, sms_outbox)
    patch_me(api_client, tokens["access"], {"full_name": "Mariama Diallo"})
    response = patch_me(api_client, tokens["access"], {"language": "fr"})
    assert response.status_code == 200
    assert User.objects.get().full_name == "Mariama Diallo"


def test_patch_with_an_empty_body_changes_nothing(api_client, sms_outbox):
    tokens = login(api_client, sms_outbox)
    patch_me(api_client, tokens["access"], {"full_name": "Mariama"})
    assert patch_me(api_client, tokens["access"], {}).status_code == 200
    assert User.objects.get().full_name == "Mariama"


def test_patch_trims_the_name_and_accepts_clearing_it(api_client, sms_outbox):
    tokens = login(api_client, sms_outbox)
    patch_me(api_client, tokens["access"], {"full_name": "  Mariama  "})
    assert User.objects.get().full_name == "Mariama"
    assert patch_me(api_client, tokens["access"], {"full_name": ""}).status_code == 200
    assert User.objects.get().full_name == ""


@pytest.mark.parametrize(
    "body",
    [
        {"language": "klingon"},
        {"full_name": "x" * 101},
        {"full_name": 12345},
        {"full_name": None},
        {"language": None},
    ],
)
def test_patch_rejects_invalid_values(api_client, sms_outbox, body):
    tokens = login(api_client, sms_outbox)
    response = patch_me(api_client, tokens["access"], body)
    assert response.status_code == 400
    assert response.json()["code"] == "validation_error"


@pytest.mark.parametrize(
    "field,value",
    [
        ("phone", "+224622000000"),
        ("role", "admin"),
        ("is_staff", True),
        ("is_superuser", True),
        ("is_active", False),
        ("id", 999),
        ("marketing_consent", True),
        ("anonymized_at", "2026-01-01T00:00:00Z"),
    ],
)
def test_patch_refuses_non_editable_fields_and_changes_nothing(
    api_client, sms_outbox, field, value
):
    tokens = login(api_client, sms_outbox)
    response = patch_me(api_client, tokens["access"], {"full_name": "Mariama", field: value})
    assert response.status_code == 400
    assert response.json()["code"] == "validation_error"
    assert field in response.json()["details"]
    user = User.objects.get()
    assert user.full_name == ""  # rien n'est appliqué, pas même le champ valide
    assert user.phone == PHONE
    assert user.role == "client"
    assert user.is_staff is False
    assert user.marketing_consent is False


def test_another_user_cannot_modify_this_profile(api_client, sms_outbox):
    alice = login(api_client, sms_outbox)
    bob = login(api_client, sms_outbox, phone=OTHER_PHONE, device_id=OTHER_DEVICE)
    patch_me(api_client, alice["access"], {"full_name": "Alice"})
    patch_me(api_client, bob["access"], {"full_name": "Bob"})
    alice_user = User.objects.get(phone_hash=User.objects.get_by_natural_key(PHONE).phone_hash)
    assert alice_user.full_name == "Alice"
    assert User.objects.get_by_natural_key(OTHER_PHONE).full_name == "Bob"
    # aucune route ne permet de cibler un autre compte par identifiant
    other_id = User.objects.get_by_natural_key(OTHER_PHONE).pk
    for url in (f"/api/v1/me/{other_id}/", f"/api/v1/users/{other_id}/"):
        response = api_client.patch(
            url, {"full_name": "Pirate"}, format="json", **bearer(alice["access"])
        )
        assert response.status_code == 404
    assert User.objects.get_by_natural_key(OTHER_PHONE).full_name == "Bob"


def test_patch_with_a_target_id_is_refused(api_client, sms_outbox):
    alice = login(api_client, sms_outbox)
    login(api_client, sms_outbox, phone=OTHER_PHONE, device_id=OTHER_DEVICE)
    other_id = User.objects.get_by_natural_key(OTHER_PHONE).pk
    response = patch_me(api_client, alice["access"], {"id": other_id, "full_name": "Pirate"})
    assert response.status_code == 400
    assert User.objects.get_by_natural_key(OTHER_PHONE).full_name == ""


def test_put_and_post_are_not_allowed_on_me(api_client, sms_outbox):
    tokens = login(api_client, sms_outbox)
    assert api_client.put(ME_URL, {}, format="json", **bearer(tokens["access"])).status_code == 405
    assert api_client.post(ME_URL, {}, format="json", **bearer(tokens["access"])).status_code == 405


# ------------------------------------------------------------------ consentements
def test_get_consents_defaults_to_false(api_client, sms_outbox):
    tokens = login(api_client, sms_outbox)
    response = api_client.get(CONSENTS_URL, **bearer(tokens["access"]))
    assert response.status_code == 200
    assert response.json() == {"marketing": False, "marketing_updated_at": None}


def test_grant_then_withdraw_marketing_consent_is_timestamped(api_client, sms_outbox):
    from freezegun import freeze_time

    with freeze_time("2026-12-21T10:00:00Z"):
        tokens = login(api_client, sms_outbox)
        response = patch_consents(api_client, tokens["access"], {"marketing": True})
    assert response.status_code == 200
    assert response.json() == {"marketing": True, "marketing_updated_at": "2026-12-21T10:00:00Z"}
    assert User.objects.get().marketing_consent is True
    with freeze_time("2026-12-21T10:05:00Z"):
        response = patch_consents(api_client, tokens["access"], {"marketing": False})
    assert response.json() == {"marketing": False, "marketing_updated_at": "2026-12-21T10:05:00Z"}
    assert User.objects.get().marketing_consent is False


def test_consent_patch_without_change_keeps_the_timestamp(api_client, sms_outbox):
    from freezegun import freeze_time

    with freeze_time("2026-12-21T10:00:00Z"):
        tokens = login(api_client, sms_outbox)
        patch_consents(api_client, tokens["access"], {"marketing": True})
    with freeze_time("2026-12-21T10:05:00Z"):
        response = patch_consents(api_client, tokens["access"], {"marketing": True})
    assert response.json()["marketing_updated_at"] == "2026-12-21T10:00:00Z"


@pytest.mark.parametrize(
    "body", [{}, {"marketing": "yes"}, {"marketing": None}, {"marketing": 1}, {"sms": True}]
)
def test_consent_requires_an_explicit_boolean(api_client, sms_outbox, body):
    tokens = login(api_client, sms_outbox)
    response = patch_consents(api_client, tokens["access"], body)
    assert response.status_code == 400
    assert response.json()["code"] == "validation_error"
    assert User.objects.get().marketing_consent is False


def test_profile_patch_does_not_touch_the_consent(api_client, sms_outbox):
    tokens = login(api_client, sms_outbox)
    patch_consents(api_client, tokens["access"], {"marketing": True})
    patch_me(api_client, tokens["access"], {"full_name": "Mariama"})
    assert User.objects.get().marketing_consent is True
    assert get_me(api_client, tokens["access"]).json()["marketing_consent"] is True


def test_consent_of_one_user_does_not_leak_to_another(api_client, sms_outbox):
    alice = login(api_client, sms_outbox)
    login(api_client, sms_outbox, phone=OTHER_PHONE, device_id=OTHER_DEVICE)
    patch_consents(api_client, alice["access"], {"marketing": True})
    assert User.objects.get_by_natural_key(OTHER_PHONE).marketing_consent is False
