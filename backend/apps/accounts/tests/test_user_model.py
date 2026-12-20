import pytest
from django.conf import settings
from django.contrib.auth import get_user_model

User = get_user_model()


def test_custom_user_model_is_configured():
    assert settings.AUTH_USER_MODEL == "accounts.User"
    assert User._meta.app_label == "accounts"


@pytest.mark.django_db
def test_create_user_hashes_password_and_is_not_staff():
    user = User.objects.create_user(username="client1", password="s3cret-pass")
    assert user.pk
    assert user.password != "s3cret-pass"
    assert user.check_password("s3cret-pass")
    assert user.is_active and not user.is_staff and not user.is_superuser


@pytest.mark.django_db
def test_create_user_without_password_has_unusable_password():
    user = User.objects.create_user(username="client2")
    assert not user.has_usable_password()


@pytest.mark.django_db
def test_create_superuser_sets_flags():
    admin = User.objects.create_superuser(username="root", password="pw-123456")
    assert admin.is_staff and admin.is_superuser


@pytest.mark.django_db
def test_create_superuser_refuses_non_staff_flag():
    with pytest.raises(ValueError, match="is_staff"):
        User.objects.create_superuser(username="r", password="x", is_staff=False)


def test_create_user_requires_username():
    with pytest.raises(ValueError, match="username"):
        User.objects.create_user(username="")


@pytest.mark.django_db
def test_username_is_unique_and_str_is_username():
    from django.db import IntegrityError, transaction

    user = User.objects.create_user(username="dup")
    assert str(user) == "dup"
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create_user(username="dup")
