"""BE-015-a (m1) : une réalisation dont le média n'est plus « prêt » ne provoque pas d'erreur 500."""

import pytest

from apps.listings import services as media_services
from apps.listings.models import Media
from apps.shops.models import ShopRealization

from .factories import ShopFactory
from .test_realizations import add, captions, error, listing
from .test_realizations_manage import gallery, rename, reorder

pytestmark = pytest.mark.django_db


def purge_media_of(item_id: int) -> None:
    media_id = ShopRealization.objects.get(pk=item_id).media_id
    Media.objects.get(pk=media_id).transition_to(Media.Status.DELETED)


def test_renaming_an_item_whose_media_is_gone_is_not_found_and_changes_nothing():
    shop = ShopFactory()
    (item,) = gallery(shop, "a")
    purge_media_of(item)
    error(rename(shop, item, "b"), 404, "not_found")
    assert ShopRealization.objects.get(pk=item).caption == "a"


def test_the_visible_items_can_still_be_reordered():
    shop = ShopFactory()
    a, hidden, b = gallery(shop, "a", "h", "b")
    purge_media_of(hidden)
    response = reorder(shop, [b, a])
    assert response.status_code == 200, response.content
    assert captions(listing(shop, shop.owner)) == ["b", "a"]
    stored = list(ShopRealization.objects.filter(shop=shop).values_list("caption", "position"))
    assert stored == [("b", 0), ("a", 1), ("h", 2)]


def test_a_hidden_item_cannot_be_named_in_the_new_order():
    shop = ShopFactory()
    a, hidden = gallery(shop, "a", "h")
    purge_media_of(hidden)
    body = error(reorder(shop, [hidden, a]), 400, "invalid_order")
    assert body["details"]["unknown"] == [hidden]


def test_a_media_purged_between_the_write_and_the_answer_gives_not_found(monkeypatch):
    shop = ShopFactory()
    (item,) = gallery(shop, "a")
    real = media_services.public_images
    calls = []

    def vanishing(ids):
        calls.append(1)
        return real(ids) if len(calls) == 1 else {}

    monkeypatch.setattr(media_services, "public_images", vanishing)
    error(rename(shop, item, "b"), 404, "not_found")
    calls.clear()
    monkeypatch.setattr(media_services, "public_images", lambda ids: {})
    error(add(shop), 404, "media_not_found")
