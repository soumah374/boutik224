"""BE-010-a (MINEUR 3) : `phone_verified_at` revient à NULL à chaque changement de numéro."""

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from apps.accounts import services

User = get_user_model()
OLD = "622 12 34 56"
NEW = "655 00 00 01"


@pytest.fixture
def verified_user():
    user = User.objects.create_user(OLD)
    user.mark_phone_verified()
    return user


def reload(user):
    return User.objects.get(pk=user.pk)


@pytest.mark.django_db
def test_partial_load_with_only_still_resets_verification(verified_user):
    partial = User.objects.only("id", "phone", "phone_verified_at").get(pk=verified_user.pk)
    partial.phone = NEW
    partial.save()
    assert reload(verified_user).phone_verified_at is None


@pytest.mark.django_db
def test_partial_load_with_update_fields_phone_resets_verification(verified_user):
    partial = User.objects.only("id", "phone", "phone_verified_at").get(pk=verified_user.pk)
    partial.phone = NEW
    partial.save(update_fields=["phone"])
    fresh = reload(verified_user)
    assert fresh.phone_verified_at is None
    assert fresh.phone == "+224655000001"


@pytest.mark.django_db
def test_partial_load_same_number_keeps_verification(verified_user):
    partial = User.objects.only("id", "phone", "phone_verified_at").get(pk=verified_user.pk)
    partial.phone = OLD
    partial.save()
    assert reload(verified_user).phone_verified_at is not None


@pytest.mark.django_db
def test_instance_built_by_hand_with_existing_pk_resets_verification(verified_user):
    ghost = User(pk=verified_user.pk, phone=NEW)
    ghost._state.adding = False
    ghost.password = verified_user.password
    ghost.date_joined = verified_user.date_joined
    ghost.save(update_fields=["phone"])
    assert reload(verified_user).phone_verified_at is None


@pytest.mark.django_db
def test_queryset_update_recomputes_fingerprint_and_resets_verification(verified_user):
    User.objects.filter(pk=verified_user.pk).update(phone=NEW)
    fresh = reload(verified_user)
    assert fresh.phone_verified_at is None
    assert User.objects.get_by_natural_key(NEW).pk == fresh.pk
    with pytest.raises(User.DoesNotExist):
        User.objects.get_by_natural_key(OLD)


@pytest.mark.django_db
def test_queryset_update_with_same_number_keeps_verification(verified_user):
    User.objects.filter(pk=verified_user.pk).update(phone=OLD)
    assert reload(verified_user).phone_verified_at is not None


@pytest.mark.django_db
def test_queryset_update_without_phone_is_untouched(verified_user):
    User.objects.filter(pk=verified_user.pk).update(full_name="Mariama")
    assert reload(verified_user).phone_verified_at is not None


@pytest.mark.django_db
def test_bulk_update_of_phone_is_refused(verified_user):
    verified_user.phone = NEW
    with pytest.raises(ValueError, match="phone"):
        User.objects.bulk_update([verified_user], ["phone"])


@pytest.mark.django_db
def test_service_update_profile_cannot_bypass_and_save_path_resets(verified_user):
    # le service de profil ne touche pas au numéro : la vérification est conservée
    services.update_profile(verified_user, {"full_name": "Mariama"})
    assert reload(verified_user).phone_verified_at is not None


@pytest.mark.django_db
def test_admin_change_form_resets_verification(client, verified_user):
    admin = User.objects.create_superuser("655 00 00 09", password="pw-123456")
    client.force_login(admin)
    url = reverse("admin:accounts_user_change", args=[verified_user.pk])
    form = client.get(url).context["adminform"].form
    data = {
        name: form.initial.get(name, "")
        for name in form.fields
        if form.initial.get(name) not in (None, False)
    }
    data.update({"phone": NEW, "role": "client", "language": "fr", "is_active": "on"})
    response = client.post(url, data)
    assert response.status_code in (200, 302)
    assert reload(verified_user).phone == "+224655000001"
    assert reload(verified_user).phone_verified_at is None


@pytest.mark.django_db
def test_queryset_update_refuses_explicit_fingerprint_or_verification_with_phone(verified_user):
    with pytest.raises(ValueError, match="phone_hash"):
        User.objects.filter(pk=verified_user.pk).update(phone=NEW, phone_hash="x" * 64)
    with pytest.raises(ValueError, match="phone_hash"):
        User.objects.filter(pk=verified_user.pk).update(phone=NEW, phone_verified_at=None)


@pytest.mark.django_db
def test_queryset_update_refuses_empty_phone(verified_user):
    with pytest.raises(ValueError, match="anonymisation"):
        User.objects.filter(pk=verified_user.pk).update(phone=None)


@pytest.mark.django_db
def test_bulk_update_of_other_fields_still_works(verified_user):
    verified_user.full_name = "Mariama"
    assert User.objects.bulk_update([verified_user], ["full_name"]) == 1
