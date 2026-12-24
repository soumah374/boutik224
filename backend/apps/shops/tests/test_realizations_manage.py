"""Galerie de réalisations (BE-022) : ordre, légende, suppression."""

import pytest

from apps.listings.models import Media

from .factories import ActiveShopFactory, ShopFactory
from .helpers import OTHER_PHONE, client_for, make_pro
from .test_realizations import add, captions, error, listing, ready, url

pytestmark = pytest.mark.django_db


def gallery(shop, *names) -> list[int]:
    return [add(shop, caption=name).json()["id"] for name in names]


def reorder(shop, ids, user=None):
    client = client_for(user or shop.owner)
    return client.put(url(shop, "order/"), {"ids": ids}, format="json")


def delete(shop, item_id, user=None):
    return client_for(user or shop.owner).delete(url(shop, f"{item_id}/"))


def rename(shop, item_id, caption, user=None):
    client = client_for(user or shop.owner)
    return client.patch(url(shop, f"{item_id}/"), {"caption": caption}, format="json")


def positions(shop) -> list[tuple[str, int]]:
    response = listing(shop, shop.owner)
    return [(item["caption"], item["position"]) for item in response.json()["results"]]


# ------------------------------------------------------------------ ordre
def test_owner_reorders_the_whole_gallery():
    shop = ActiveShopFactory()
    a, b, c = gallery(shop, "a", "b", "c")
    response = reorder(shop, [c, a, b])
    assert response.status_code == 200, response.content
    assert [item["id"] for item in response.json()["results"]] == [c, a, b]
    assert positions(shop) == [("c", 0), ("a", 1), ("b", 2)]


def test_a_full_gallery_can_be_reversed():
    shop = ShopFactory()
    ids = gallery(shop, *[str(n) for n in range(30)])
    assert reorder(shop, ids[::-1]).status_code == 200
    assert [name for name, _ in positions(shop)] == [str(n) for n in range(29, -1, -1)]


def test_an_empty_gallery_accepts_an_empty_order():
    shop = ShopFactory()
    assert reorder(shop, []).json() == {"results": []}


@pytest.mark.parametrize(
    ("build", "expected"),
    [
        (lambda a, b, f: [a], {"missing": True, "unknown": [], "duplicates": []}),
        (lambda a, b, f: [a, b, b], {"missing": False, "unknown": [], "duplicates": ["b"]}),
        (lambda a, b, f: [a, b, f], {"missing": False, "unknown": ["f"], "duplicates": []}),
        (lambda a, b, f: [a, f], {"missing": True, "unknown": ["f"], "duplicates": []}),
        (lambda a, b, f: [], {"missing": True, "unknown": [], "duplicates": []}),
    ],
)
def test_an_incomplete_or_foreign_order_changes_nothing(build, expected):
    shop = ShopFactory()
    a, b = gallery(shop, "a", "b")
    foreign_shop = ShopFactory()
    (foreign,) = gallery(foreign_shop, "z")
    names = {"a": a, "b": b, "f": foreign}
    body = error(reorder(shop, build(a, b, foreign)), 400, "invalid_order")
    assert body["details"] == {
        "missing": [item for item in (a, b) if item not in build(a, b, foreign)]
        if expected["missing"]
        else [],
        "unknown": [names[key] for key in expected["unknown"]],
        "duplicates": [names[key] for key in expected["duplicates"]],
    }
    assert positions(shop) == [("a", 0), ("b", 1)]
    assert positions(foreign_shop) == [("z", 0)]


@pytest.mark.parametrize("ids", ["1,2", [1.5], ["x"], [0], [True], None, list(range(1, 32))])
def test_the_order_must_be_a_short_list_of_identifiers(ids):
    shop = ShopFactory()
    error(reorder(shop, ids), 400, "validation_error")


def test_a_closed_shop_cannot_be_reordered():
    shop = ActiveShopFactory()
    ids = gallery(shop, "a", "b")
    shop.transition_to("closed")
    error(reorder(shop, ids[::-1]), 409, "invalid_transition")


def test_a_failure_while_saving_the_order_changes_nothing(monkeypatch):
    from apps.shops import services
    from apps.shops.models import ShopRealization

    shop = ShopFactory()
    a, b = gallery(shop, "a", "b")
    real = ShopRealization.save
    calls = []

    def fail_on_second(self, *args, **kwargs):
        calls.append(self.pk)
        if len(calls) == 2:
            raise RuntimeError("panne")
        return real(self, *args, **kwargs)

    monkeypatch.setattr(ShopRealization, "save", fail_on_second)
    with pytest.raises(RuntimeError):
        services.reorder_realizations(shop.owner, shop, [b, a])
    assert positions(shop) == [("a", 0), ("b", 1)]


# ------------------------------------------------------------------ légende
def test_owner_changes_a_caption():
    shop = ActiveShopFactory()
    (item,) = gallery(shop, "a")
    response = rename(shop, item, " Porte\nsculptée 622123456 ")
    assert response.status_code == 200, response.content
    assert response.json()["caption"] == "Porte sculptée [PHONE]"
    assert captions(listing(shop)) == ["Porte sculptée [PHONE]"]


def test_a_caption_can_be_cleared():
    shop = ShopFactory()
    (item,) = gallery(shop, "a")
    assert rename(shop, item, "").json()["caption"] == ""


def test_only_the_caption_can_be_changed():
    shop = ShopFactory()
    (item,) = gallery(shop, "a")
    client = client_for(shop.owner)
    for body in ({}, {"position": 3}, {"caption": "b", "media_id": str(ready(shop).pk)}):
        error(client.patch(url(shop, f"{item}/"), body, format="json"), 400, "validation_error")
    assert captions(listing(shop, shop.owner)) == ["a"]


# ------------------------------------------------------------------ suppression
def test_deleting_closes_the_gap_and_keeps_the_media():
    shop = ShopFactory()
    media = ready(shop)
    first = add(shop, media, caption="a").json()["id"]
    gallery(shop, "b", "c")
    response = delete(shop, first)
    assert response.status_code == 204
    assert positions(shop) == [("b", 0), ("c", 1)]
    media.refresh_from_db()
    assert media.status == Media.Status.READY
    assert add(shop, media, caption="a").status_code == 201
    assert positions(shop) == [("b", 0), ("c", 1), ("a", 2)]


def test_deleting_twice_gives_not_found():
    shop = ShopFactory()
    (item,) = gallery(shop, "a")
    assert delete(shop, item).status_code == 204
    error(delete(shop, item), 404, "not_found")


def test_a_full_gallery_accepts_a_new_item_after_a_deletion():
    shop = ShopFactory()
    ids = gallery(shop, *[str(n) for n in range(30)])
    delete(shop, ids[0])
    assert add(shop).status_code == 201


def test_a_closed_shop_can_still_remove_but_not_edit():
    shop = ActiveShopFactory()
    (item,) = gallery(shop, "a")
    shop.transition_to("closed")
    error(rename(shop, item, "b"), 409, "invalid_transition")
    assert delete(shop, item).status_code == 204


# ------------------------------------------------------------------ accès
def test_items_of_another_shop_are_unknown_through_my_shop():
    mine, theirs = ShopFactory(), ShopFactory()
    (item,) = gallery(theirs, "z")
    error(delete(mine, item), 404, "not_found")
    error(rename(mine, item, "pirate"), 404, "not_found")
    assert captions(listing(theirs, theirs.owner)) == ["z"]


def test_third_party_cannot_manage_a_public_gallery():
    shop = ActiveShopFactory()
    (item,) = gallery(shop, "a")
    other = make_pro(OTHER_PHONE)
    error(delete(shop, item, other), 403, "not_owner")
    error(rename(shop, item, "x", other), 403, "not_owner")
    error(reorder(shop, [item], other), 403, "not_owner")
    assert captions(listing(shop)) == ["a"]


def test_third_party_learns_nothing_about_items_of_an_unpublished_shop():
    shop = ShopFactory()
    (item,) = gallery(shop, "a")
    other = make_pro(OTHER_PHONE)
    for response in (
        delete(shop, item, other),
        rename(shop, item, "x", other),
        reorder(shop, [item], other),
        reorder(shop, "n'importe quoi", other),
    ):
        error(response, 404, "not_found")
    assert captions(listing(shop, shop.owner)) == ["a"]


def test_anonymous_cannot_manage():
    shop = ActiveShopFactory()
    (item,) = gallery(shop, "a")
    client = client_for(None)
    assert client.delete(url(shop, f"{item}/")).status_code == 401
    assert client.patch(url(shop, f"{item}/"), {}, format="json").status_code == 401
    assert client.put(url(shop, "order/"), {}, format="json").status_code == 401
