import pytest
from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from django.core.exceptions import FieldError, ValidationError
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from freezegun import freeze_time

from apps.core.crypto import blind_index, decrypt

User = get_user_model()
PHONE = "+224622123456"


def raw_row(user):
    with connection.cursor() as cursor:
        cursor.execute("SELECT phone, phone_hash FROM accounts_user WHERE id = %s", [user.pk])
        return cursor.fetchone()


def test_custom_user_model_is_configured():
    assert settings.AUTH_USER_MODEL == "accounts.User"
    assert User._meta.app_label == "accounts"


def test_phone_is_the_login_identifier_and_there_is_no_username():
    assert User.USERNAME_FIELD == "phone"
    assert User.REQUIRED_FIELDS == []
    assert "username" not in {f.name for f in User._meta.get_fields()}


def test_role_choices_and_default():
    assert [value for value, _ in User.Role.choices] == [
        "client",
        "pro",
        "ambassador",
        "moderator",
        "admin",
    ]
    assert User._meta.get_field("role").default == User.Role.CLIENT


@pytest.mark.django_db
def test_create_user_normalizes_phone_and_sets_defaults():
    user = User.objects.create_user("622 12 34 56", password="s3cret-pass")
    user.refresh_from_db()
    assert user.phone == PHONE
    assert user.check_password("s3cret-pass")
    assert user.role == User.Role.CLIENT
    assert user.language == "fr"
    assert user.is_active and not user.is_staff and not user.is_superuser
    assert user.phone_verified_at is None and user.is_phone_verified is False


@pytest.mark.django_db
def test_create_user_without_password_has_unusable_password():
    assert not User.objects.create_user("622123456").has_usable_password()


@pytest.mark.django_db
@pytest.mark.parametrize("raw", ["", "622 12 34", "+221771234567", "abc", None])
def test_create_user_refuses_invalid_numbers(raw):
    with pytest.raises(ValidationError) as exc:
        User.objects.create_user(raw)
    assert exc.value.code == "invalid_phone"
    assert not User.objects.exists()


@pytest.mark.django_db
def test_manager_refuses_same_number_typed_in_two_formats():
    User.objects.create_user("622 12 34 56")
    with pytest.raises(ValidationError) as exc:
        User.objects.create_user("+224-622-12-34-56")
    assert exc.value.code == "phone_taken"
    assert User.objects.count() == 1


@pytest.mark.django_db
def test_database_refuses_duplicate_even_when_python_checks_are_bypassed():
    User.objects.create_user("622 12 34 56")
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create(phone="00224622123456")  # save() sans full_clean
    assert User.objects.count() == 1


@pytest.mark.django_db
def test_full_clean_refuses_duplicate_with_validation_error():
    User.objects.create_user("622 12 34 56")
    twin = User(phone="224622123456")
    with pytest.raises(ValidationError) as exc:
        twin.full_clean()
    assert "phone" in exc.value.message_dict


@pytest.mark.django_db
def test_full_clean_on_existing_user_does_not_flag_itself():
    user = User.objects.create_user("622 12 34 56")
    user.full_clean()


@pytest.mark.django_db
def test_full_clean_normalizes_and_rejects_invalid_phone():
    user = User(phone="622 12 34 56")
    user.full_clean(exclude=["password"])
    assert user.phone == PHONE
    with pytest.raises(ValidationError) as exc:
        User(phone="12345").full_clean(exclude=["password"])
    assert "phone" in exc.value.message_dict


@pytest.mark.django_db
def test_phone_is_encrypted_at_rest():
    user = User.objects.create_user("622 12 34 56")
    ciphertext, fingerprint = raw_row(user)
    for clear in ("622123456", "622 12 34 56", "6221234", PHONE):
        assert clear not in ciphertext
        assert clear not in fingerprint
    assert decrypt(ciphertext) == PHONE
    assert fingerprint == blind_index(PHONE)
    assert User.objects.get(pk=user.pk).phone == PHONE


@pytest.mark.django_db
def test_two_encryptions_differ_while_fingerprint_is_stable():
    user = User.objects.create_user("622 12 34 56")
    first_cipher, first_hash = raw_row(user)
    user.save()
    second_cipher, second_hash = raw_row(user)
    assert first_cipher != second_cipher
    assert first_hash == second_hash
    assert decrypt(first_cipher) == decrypt(second_cipher) == PHONE


@pytest.mark.django_db
def test_changing_phone_updates_fingerprint_and_resets_verification():
    user = User.objects.create_user("622 12 34 56")
    user.mark_phone_verified()
    user.phone = "655 00 00 01"
    user.save()
    _, fingerprint = raw_row(user)
    assert fingerprint == blind_index("+224655000001")
    user.refresh_from_db()
    assert user.phone_verified_at is None


@pytest.mark.django_db
def test_saving_without_phone_change_keeps_verification():
    user = User.objects.create_user("622 12 34 56")
    user.mark_phone_verified()
    user.refresh_from_db()
    user.save()
    user.refresh_from_db()
    assert user.is_phone_verified


@pytest.mark.django_db
def test_clear_text_lookups_on_the_encrypted_column_are_forbidden():
    with pytest.raises(FieldError):
        list(User.objects.filter(phone=PHONE))


@pytest.mark.django_db
def test_get_by_natural_key_uses_the_fingerprint():
    user = User.objects.create_user("622 12 34 56")
    assert User.objects.get_by_natural_key("+224 622 12 34 56") == user
    assert User.objects.get_by_natural_key("622123456") == user


@pytest.mark.django_db
@pytest.mark.parametrize("raw", ["655 00 00 01", "n'importe quoi", ""])
def test_get_by_natural_key_raises_does_not_exist_for_unknown_or_invalid(raw):
    User.objects.create_user("622 12 34 56")
    with pytest.raises(User.DoesNotExist):
        User.objects.get_by_natural_key(raw)


@pytest.mark.django_db
def test_authenticate_accepts_any_usual_phone_format():
    user = User.objects.create_user("622 12 34 56", password="s3cret-pass")
    assert authenticate(username="622-12-34-56", password="s3cret-pass") == user
    assert authenticate(username="622 12 34 56", password="mauvais") is None
    assert authenticate(username="abc", password="s3cret-pass") is None


@pytest.mark.django_db
def test_str_and_repr_never_expose_the_number():
    user = User.objects.create_user("622 12 34 56")
    for text in (str(user), repr(user), f"{user!r}"):
        assert "622123456" not in text and "6221234" not in text
    assert "******56" in str(user)


@pytest.mark.django_db
@freeze_time("2026-03-04 10:00:00")
def test_mark_phone_verified_sets_utc_timestamp():
    user = User.objects.create_user("622 12 34 56")
    user.mark_phone_verified()
    user.refresh_from_db()
    assert user.is_phone_verified
    assert user.phone_verified_at.isoformat() == "2026-03-04T10:00:00+00:00"


@pytest.mark.django_db
def test_create_superuser_is_admin_staff_and_superuser():
    admin = User.objects.create_superuser("622 12 34 56", password="pw-123456")
    assert admin.phone == PHONE
    assert admin.is_staff and admin.is_superuser
    assert admin.role == User.Role.ADMIN


@pytest.mark.django_db
def test_create_superuser_refuses_wrong_flags_or_role():
    with pytest.raises(ValueError, match="is_staff"):
        User.objects.create_superuser("622123456", "x", is_staff=False)
    with pytest.raises(ValueError, match="is_superuser"):
        User.objects.create_superuser("622123456", "x", is_superuser=False)
    with pytest.raises(ValueError, match="role"):
        User.objects.create_superuser("622123456", "x", role=User.Role.CLIENT)


@pytest.mark.django_db
@pytest.mark.parametrize("role", ["moderator", "admin"])
def test_back_office_roles_get_is_staff_automatically(role):
    assert User.objects.create_user("622123456", role=role).is_staff is True


@pytest.mark.django_db
@pytest.mark.parametrize("role", ["client", "pro", "ambassador"])
def test_public_roles_are_not_staff_by_default(role):
    assert User.objects.create_user("622123456", role=role).is_staff is False


@pytest.mark.django_db
def test_full_clean_refuses_back_office_role_without_staff_flag():
    user = User(phone="622123456", role=User.Role.ADMIN, is_staff=False)
    with pytest.raises(ValidationError) as exc:
        user.full_clean(exclude=["password"])
    assert "role" in exc.value.message_dict


@pytest.mark.django_db
def test_full_clean_refuses_superuser_that_is_not_admin():
    user = User(phone="622123456", role=User.Role.PRO, is_staff=True, is_superuser=True)
    with pytest.raises(ValidationError) as exc:
        user.full_clean(exclude=["password"])
    assert "role" in exc.value.message_dict


@pytest.mark.django_db
def test_unknown_role_or_language_is_refused():
    with pytest.raises(ValidationError) as exc:
        User(phone="622123456", role="boss", language="xx").full_clean(exclude=["password"])
    assert {"role", "language"} <= set(exc.value.message_dict)


@pytest.mark.django_db
def test_createsuperuser_command_accepts_a_phone_number():
    call_command("createsuperuser", interactive=False, phone="622 12 34 56", verbosity=0)
    user = User.objects.get_by_natural_key(PHONE)
    assert user.is_superuser and user.role == User.Role.ADMIN


def test_system_checks_pass():
    call_command("check", verbosity=0)
