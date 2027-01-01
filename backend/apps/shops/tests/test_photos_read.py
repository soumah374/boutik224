"""BE-077 : la lecture d'une photo de vitrine donne ses miniatures publiques."""

import pytest

from apps.listings.models import Media
from apps.listings.tests.factories import ReadyMediaFactory
from apps.shops.models import ShopPhoto

from .factories import ActiveShopFactory, ShopFactory
from .helpers import SHOPS_URL, client_for, give_photo, shop_url

pytestmark = pytest.mark.django_db

# Vitrine, métiers, photos, médias.
READ_QUERIES = 4


def photos_of(shop, user=None) -> list[dict]:
    response = client_for(user).get(shop_url(shop.pk))
    assert response.status_code == 200, response.content
    return response.json()["photos"]


def legacy_photo(shop) -> ShopPhoto:
    """Photo à clé libre d'avant BE-077 : aucun fichier derrière."""
    return ShopPhoto.objects.create(shop=shop, storage_key=f"shops/{shop.pk}/facade.jpg")


def test_each_photo_gives_its_public_thumbnails():
    shop = ShopFactory()
    media = ReadyMediaFactory(owner=shop.owner, width=1600, height=1200)
    body = {"media_id": str(media.pk)}

    added = client_for(shop.owner).post(shop_url(shop.pk, "photos/"), body, format="json").json()

    assert set(added) == {"id", "key", "images"}
    assert added["key"] == str(media.pk)  # obsolète, gardée pour l'application en service
    assert sorted(added["images"], key=int) == ["200", "600", "1200"]
    assert added["images"]["200"] == {
        "url": f"https://media.boutik224.test/media/{media.pk}/200.webp",
        "width": 200,
        "height": 150,
    }
    assert photos_of(shop, shop.owner) == [added]
    assert client_for(shop.owner).get(f"{SHOPS_URL}mine/").json()["photos"] == [added]


def test_the_public_page_never_exposes_a_private_key():
    shop = ActiveShopFactory()
    legacy_photo(shop)

    content = client_for(None).get(shop_url(shop.pk)).content.decode()

    for private in ("uploads/", "masters/", "shops/"):
        assert private not in content.replace("/api/v1/shops/", "")


def test_a_photo_whose_media_was_deleted_disappears_from_every_read():
    shop = ActiveShopFactory()
    media = ShopPhoto.objects.get(shop=shop).media_id
    Media.objects.get(pk=media).transition_to(Media.Status.DELETED)

    assert photos_of(shop) == []
    assert photos_of(shop, shop.owner) == []


def test_a_legacy_photo_without_media_is_not_published():
    shop = ShopFactory()
    legacy_photo(shop)

    assert photos_of(shop, shop.owner) == []


@pytest.mark.parametrize("count", [1, 10])
def test_reading_photos_takes_a_constant_number_of_queries(count, django_assert_num_queries):
    shop = ActiveShopFactory()
    for _ in range(count - 1):
        give_photo(shop)
    client = client_for(shop.owner)

    with django_assert_num_queries(READ_QUERIES):
        public = client_for(None).get(shop_url(shop.pk))
    with django_assert_num_queries(READ_QUERIES):
        mine = client.get(f"{SHOPS_URL}mine/")

    assert len(public.json()["photos"]) == len(mine.json()["photos"]) == count
