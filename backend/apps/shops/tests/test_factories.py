import pytest

from apps.shops.models import Shop
from apps.shops.tests.factories import ActiveShopFactory, ShopFactory, ShopPhotoFactory

pytestmark = pytest.mark.django_db


def test_shop_factory_creates_a_registered_shop_with_its_owner():
    shop = ShopFactory()
    assert shop.status == Shop.Status.REGISTERED
    assert shop.owner.role == "pro"
    assert shop.short_code


def test_two_shops_have_distinct_owners_and_short_codes():
    first, second = ShopFactory(), ShopFactory()
    assert first.owner_id != second.owner_id
    assert first.short_code != second.short_code


def test_shop_photo_factory_attaches_to_a_shop():
    photo = ShopPhotoFactory()
    assert photo.shop.photos.get() == photo


def test_active_shop_factory_is_complete_and_goes_through_the_state_machine():
    shop = ActiveShopFactory()
    assert shop.status == Shop.Status.ACTIVE
    assert shop.activated_at is not None
    assert shop.missing_for_activation() == []
