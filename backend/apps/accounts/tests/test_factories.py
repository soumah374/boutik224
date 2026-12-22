import pytest

from apps.accounts.models import User
from apps.accounts.tests.factories import (
    AmbassadorFactory,
    ModeratorFactory,
    ProUserFactory,
    UserFactory,
)

pytestmark = pytest.mark.django_db


def test_user_factory_creates_a_valid_client_with_a_distinct_phone():
    first, second = UserFactory(), UserFactory()
    assert first.role == User.Role.CLIENT
    assert first.phone != second.phone
    assert first.phone.startswith("+224")
    assert not first.is_phone_verified


def test_user_factory_uses_the_manager_so_the_phone_is_hashed_and_unique():
    user = UserFactory()
    assert user.phone_hash
    assert User.objects.get_by_natural_key(user.phone) == user


def test_user_factory_accepts_overrides():
    user = UserFactory(phone="622 12 34 56", full_name="Mariama")
    assert user.phone == "+224622123456"
    assert user.full_name == "Mariama"


def test_verified_trait_marks_the_phone_verified():
    assert UserFactory(verified=True).is_phone_verified


def test_role_factories():
    assert ProUserFactory().role == User.Role.PRO
    assert AmbassadorFactory().role == User.Role.AMBASSADOR
    moderator = ModeratorFactory()
    assert moderator.role == User.Role.MODERATOR
    assert moderator.is_staff


def test_user_factory_password_is_unusable_by_default():
    assert not UserFactory().has_usable_password()


def test_user_factory_can_set_a_password():
    assert UserFactory(password="Secret-123-test").check_password("Secret-123-test")
