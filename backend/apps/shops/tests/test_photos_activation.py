"""BE-077 : une vitrine n'est active qu'avec une photo réellement disponible."""

import pytest

from apps.accounts.models import User
from apps.listings.models import Media
from apps.shops import services
from apps.shops.errors import ShopIncompleteError
from apps.shops.models import Shop, ShopPhoto

from .factories import ActiveShopFactory, ShopFactory
from .helpers import client_for, give_photo, shop_url

pytestmark = pytest.mark.django_db


def ready_to_activate():
    """Vitrine complète, photo exceptée."""
    shop = ActiveShopFactory()
    Shop.objects.filter(pk=shop.pk).update(status=Shop.Status.PHONE_VERIFIED)
    shop.photos.all().delete()
    return Shop.objects.get(pk=shop.pk)


def legacy_photo(shop, name="facade") -> ShopPhoto:
    return ShopPhoto.objects.create(shop=shop, storage_key=f"shops/{shop.pk}/{name}.jpg")


def lose_media(photo: ShopPhoto) -> None:
    Media.objects.get(pk=str(photo.media_id)).transition_to(Media.Status.DELETED)


def activate(shop):
    return client_for(shop.owner).post(shop_url(shop.pk, "activate/"))


def remove(shop, photo):
    return client_for(shop.owner).delete(shop_url(shop.pk, f"photos/{photo.pk}/"))


def assert_missing_photo(response):
    assert response.status_code == 422, response.content
    body = response.json()
    assert body["code"] == "shop_incomplete"
    assert body["details"] == {"missing": ["photo"]}


@pytest.mark.parametrize("unavailable", ["legacy", "deleted_media"])
def test_a_photo_without_an_available_file_does_not_activate(unavailable):
    shop = ready_to_activate()
    if unavailable == "legacy":
        legacy_photo(shop)
    else:
        lose_media(give_photo(shop))

    assert_missing_photo(activate(shop))
    assert Shop.objects.get(pk=shop.pk).status == Shop.Status.PHONE_VERIFIED


def test_a_real_photo_activates():
    shop = ready_to_activate()
    legacy_photo(shop)
    give_photo(shop)

    assert activate(shop).status_code == 200


def test_a_suspended_shop_without_an_available_photo_cannot_be_reinstated():
    shop = ActiveShopFactory()
    services.suspend_shop(shop.pk)
    lose_media(shop.photos.get())

    with pytest.raises(ShopIncompleteError):
        services.reinstate_shop(shop.pk)


@pytest.mark.parametrize("others", [[], ["legacy"], ["deleted_media"]])
def test_an_active_shop_keeps_its_last_available_photo(others):
    """Les photos sans fichier ne comptent pas comme remplaçantes."""
    shop = ActiveShopFactory()
    last = shop.photos.get()
    for other in others:
        if other == "legacy":
            legacy_photo(shop)
        else:
            lose_media(give_photo(shop))

    assert_missing_photo(remove(shop, last))
    assert shop.photos.filter(pk=last.pk).exists()


def test_an_active_shop_can_remove_a_photo_when_another_remains():
    shop = ActiveShopFactory()
    first = shop.photos.get()
    give_photo(shop)

    assert remove(shop, first).status_code == 204


@pytest.mark.parametrize("kind", ["legacy", "deleted_media"])
def test_a_photo_without_a_file_can_always_be_removed(kind):
    shop = ActiveShopFactory()
    if kind == "legacy":
        photo = legacy_photo(shop)
        shop.photos.exclude(pk=photo.pk).delete()
    else:
        photo = shop.photos.get()
        lose_media(photo)

    assert remove(shop, photo).status_code == 204


def test_losing_the_media_does_not_change_the_status_by_itself():
    """Aucune transition automatique : la suspension reste une décision de modération."""
    shop = ActiveShopFactory()
    lose_media(shop.photos.get())

    response = client_for(None).get(shop_url(shop.pk))

    assert response.status_code == 200
    assert (response.json()["status"], response.json()["photos"]) == ("active", [])


def test_hidden_photos_do_not_count_towards_the_limit():
    """Le propriétaire ne les voit pas : il ne pourrait pas les retirer."""
    shop = ShopFactory()
    legacy_photo(shop)
    lose_media(give_photo(shop))

    for _ in range(10):
        give_photo(shop)

    assert len(client_for(shop.owner).get(shop_url(shop.pk)).json()["photos"]) == 10


def test_a_suspended_account_is_refused_even_with_a_stale_instance():
    from apps.accounts.errors import AccountDisabledError

    shop = ShopFactory()
    owner = User.objects.get(pk=shop.owner_id)
    User.objects.filter(pk=owner.pk).update(is_active=False)

    with pytest.raises(AccountDisabledError):
        give_photo(shop, owner)
