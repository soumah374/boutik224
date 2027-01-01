"""BE-077 : ordre des photos de la vitrine, la première étant la couverture."""

import pytest

from apps.accounts.models import User
from apps.listings.models import Media
from apps.shops.models import ShopPhoto

from .factories import ActiveShopFactory, ShopFactory
from .helpers import OTHER_PHONE, client_for, give_photo, make_pro, shop_url

pytestmark = pytest.mark.django_db


def shop_with_photos(count: int = 3, factory=ShopFactory):
    shop = factory()
    existing = list(shop.photos.all())
    for _ in range(count - len(existing)):
        give_photo(shop)
    return shop, [photo.pk for photo in shop.photos.all()]


def reorder(shop, ids, client=None):
    client = client or client_for(shop.owner)
    return client.put(shop_url(shop.pk, "photos/order/"), {"ids": ids}, format="json")


def order_of(shop) -> list[int]:
    response = client_for(shop.owner).get(shop_url(shop.pk))
    return [photo["id"] for photo in response.json()["photos"]]


def positions(shop) -> list[int]:
    return list(ShopPhoto.objects.filter(shop=shop).values_list("position", flat=True))


def test_the_owner_chooses_the_cover():
    shop, (a, b, c) = shop_with_photos()

    response = reorder(shop, [c, a, b])

    assert response.status_code == 200, response.content
    assert [photo["id"] for photo in response.json()["results"]] == [c, a, b]
    assert set(response.json()["results"][0]) == {"id", "key", "images"}
    assert order_of(shop) == [c, a, b]


def test_a_new_photo_goes_after_the_others():
    shop, (a, b, c) = shop_with_photos()
    reorder(shop, [c, b, a])

    added = give_photo(shop)

    assert order_of(shop) == [c, b, a, added.pk]


def test_removing_a_photo_closes_the_gap():
    shop, (a, b, c) = shop_with_photos()

    assert client_for(shop.owner).delete(shop_url(shop.pk, f"photos/{a}/")).status_code == 204

    assert order_of(shop) == [b, c]
    assert positions(shop) == [0, 1]


@pytest.mark.parametrize(
    ("build", "details"),
    [
        (lambda a, b, c: [a, b], "missing"),
        (lambda a, b, c: [a, b, c, 999_999], "unknown"),
        (lambda a, b, c: [a, b, c, a], "duplicates"),
        (lambda a, b, c: [], "missing"),
    ],
)
def test_the_list_must_hold_every_photo_once(build, details):
    shop, ids = shop_with_photos()

    response = reorder(shop, build(*ids))

    assert response.status_code == 400, response.content
    body = response.json()
    assert body["code"] == "invalid_order"
    assert "photo" in body["message"]
    assert body["details"][details]
    assert order_of(shop) == ids


@pytest.mark.parametrize("body", [{}, {"ids": "1"}, {"ids": ["1"]}, {"ids": [1], "x": 1}])
def test_invalid_requests(body):
    shop, _ = shop_with_photos(1)
    url = shop_url(shop.pk, "photos/order/")

    response = client_for(shop.owner).put(url, body, format="json")

    assert response.status_code == 400
    assert response.json()["code"] == "validation_error"


def test_photos_that_are_not_published_are_left_out_and_placed_last():
    shop, (a, b, c) = shop_with_photos()
    hidden = ShopPhoto.objects.get(pk=a)
    Media.objects.get(pk=hidden.media_id).transition_to(Media.Status.DELETED)

    response = reorder(shop, [c, b])

    assert response.status_code == 200, response.content
    assert list(shop.photos.values_list("pk", flat=True)) == [c, b, a]


def test_an_owner_set_back_to_client_can_still_reorder_and_remove():
    shop, (a, b) = shop_with_photos(2)
    client = client_for(shop.owner)
    User.objects.filter(pk=shop.owner_id).update(role=User.Role.CLIENT)

    assert reorder(shop, [b, a], client=client).status_code == 200
    assert client.delete(shop_url(shop.pk, f"photos/{b}/")).status_code == 204
    assert order_of(shop) == [a]


def test_a_closed_shop_cannot_be_reordered():
    shop, ids = shop_with_photos(2, factory=ActiveShopFactory)
    shop.transition_to("closed")

    response = reorder(shop, ids[::-1])

    assert response.status_code == 409
    assert response.json()["code"] == "invalid_transition"


def test_only_the_owner_reorders():
    shop, ids = shop_with_photos(2, factory=ActiveShopFactory)

    third = reorder(shop, ids, client=client_for(make_pro(OTHER_PHONE)))

    assert (third.status_code, third.json()["code"]) == (403, "not_owner")
    assert reorder(shop, ids, client=client_for(None)).status_code == 401
