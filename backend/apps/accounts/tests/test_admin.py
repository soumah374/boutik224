import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

User = get_user_model()


@pytest.fixture
def staff_client(client):
    admin = User.objects.create_superuser("655 00 00 01", password="pw-123456")
    client.force_login(admin)
    return client


@pytest.mark.django_db
def test_changelist_masks_phone_numbers(staff_client):
    User.objects.create_user("622 12 34 56")
    response = staff_client.get(reverse("admin:accounts_user_changelist"))
    body = response.content.decode()
    assert response.status_code == 200
    assert "+224 ******56" in body
    assert "622123456" not in body and "622 12 34 56" not in body


@pytest.mark.django_db
def test_changelist_search_goes_through_the_fingerprint(staff_client):
    User.objects.create_user("622 12 34 56")
    url = reverse("admin:accounts_user_changelist")
    found = staff_client.get(url, {"q": "622-12-34-56"}).content.decode()
    assert "+224 ******56" in found
    missing = staff_client.get(url, {"q": "622 12 34 57"}).content.decode()
    assert "+224 ******56" not in missing
    garbage = staff_client.get(url, {"q": "abc"})
    assert garbage.status_code == 200


@pytest.mark.django_db
def test_add_form_creates_user_with_normalized_phone(staff_client):
    response = staff_client.post(
        reverse("admin:accounts_user_add"),
        {"phone": "622 12 34 56", "role": "client", "language": "fr"},
    )
    assert response.status_code == 302
    assert User.objects.get_by_natural_key("+224622123456").role == "client"


@pytest.mark.django_db
def test_add_form_rejects_duplicates_and_invalid_numbers(staff_client):
    User.objects.create_user("622 12 34 56")
    url = reverse("admin:accounts_user_add")
    duplicate = staff_client.post(
        url, {"phone": "+224 622 12 34 56", "role": "client", "language": "fr"}
    )
    assert duplicate.status_code == 200 and "existe déjà" in duplicate.content.decode()
    invalid = staff_client.post(url, {"phone": "123", "role": "client", "language": "fr"})
    assert invalid.status_code == 200 and "Numéro de téléphone invalide" in invalid.content.decode()
    assert User.objects.count() == 2


@pytest.mark.django_db
def test_change_form_renders_and_saves(staff_client):
    user = User.objects.create_user("622 12 34 56")
    url = reverse("admin:accounts_user_change", args=[user.pk])
    assert staff_client.get(url).status_code == 200
    response = staff_client.post(
        url,
        {
            "phone": "622 12 34 56",
            "role": "pro",
            "language": "fr",
            "is_active": "on",
            "date_joined_0": "2026-01-01",
            "date_joined_1": "10:00:00",
        },
    )
    assert response.status_code == 302
    user.refresh_from_db()
    assert user.role == "pro"


@pytest.mark.django_db
def test_admin_change_page_of_an_anonymized_user_renders(staff_client):
    from apps.accounts import services

    user = User.objects.create_user("+224622123456", full_name="Mariama")
    services.anonymize_account(user)
    response = staff_client.get(reverse("admin:accounts_user_change", args=[user.pk]))
    assert response.status_code == 200
    assert "Mariama" not in response.content.decode()
