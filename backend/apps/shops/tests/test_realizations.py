"""Galerie de réalisations (BE-022, F-11) : ajout, lecture, limite de 30, accès."""

import uuid

import pytest

from apps.listings.models import Media
from apps.listings.tests.factories import MediaFactory, ReadyMediaFactory

from .factories import ActiveShopFactory, ShopFactory
from .helpers import OTHER_PHONE, client_for, make_pro, shop_url

pytestmark = pytest.mark.django_db

WIDTHS = ["200", "600", "1200"]


def url(shop, suffix: str = "") -> str:
    return shop_url(shop.pk, f"realizations/{suffix}")


def ready(shop, **kwargs):
    return ReadyMediaFactory(owner=shop.owner, **kwargs)


def add(shop, media=None, client=None, **body):
    media = media or ready(shop)
    client = client or client_for(shop.owner)
    return client.post(url(shop), {"media_id": str(media.pk), **body}, format="json")


def listing(shop, user=None):
    return client_for(user).get(url(shop))


def captions(response) -> list[str]:
    assert response.status_code == 200, response.content
    return [item["caption"] for item in response.json()["results"]]


def error(response, status: int, code: str) -> dict:
    assert response.status_code == status, response.content
    body = response.json()
    assert body["code"] == code, body
    assert set(body) == {"code", "message", "details"}
    return body


# ------------------------------------------------------------------ ajout et lecture
def test_owner_adds_a_realization_with_a_caption():
    shop = ActiveShopFactory()
    media = ready(shop, width=1600, height=1200)
    response = add(shop, media, caption="  Robe de   mariée ")
    assert response.status_code == 201, response.content
    body = response.json()
    assert set(body) == {"id", "caption", "position", "images"}
    assert body["caption"] == "Robe de mariée"
    assert body["position"] == 0
    assert body["images"]["200"] == {
        "url": f"https://media.boutik224.test/media/{media.pk}/200.webp",
        "width": 200,
        "height": 150,
    }
    assert sorted(body["images"], key=int) == WIDTHS


def test_the_caption_is_optional():
    shop = ShopFactory()
    response = add(shop)
    assert response.status_code == 201
    assert response.json()["caption"] == ""


def test_realizations_are_listed_in_the_order_of_addition():
    shop = ActiveShopFactory()
    for caption in ("a", "b", "c"):
        add(shop, caption=caption)
    response = listing(shop)
    assert captions(response) == ["a", "b", "c"]
    assert [item["position"] for item in response.json()["results"]] == [0, 1, 2]


def test_private_storage_prefixes_are_never_exposed():
    shop = ActiveShopFactory()
    add(shop)
    content = listing(shop).content.decode()
    assert "uploads/" not in content
    assert "masters/" not in content


def test_the_shop_photos_are_untouched_by_the_gallery():
    shop = ActiveShopFactory()
    add(shop)
    detail = client_for(None).get(shop_url(shop.pk)).json()
    assert len(detail["photos"]) == 1
    assert set(detail["photos"][0]) == {"id", "key", "images"}


# ------------------------------------------------------------------ média
@pytest.mark.parametrize("status", [Media.Status.PENDING, Media.Status.UPLOADED])
def test_a_media_still_being_processed_is_refused(status):
    shop = ShopFactory()
    media = MediaFactory(owner=shop.owner)
    if status == Media.Status.UPLOADED:
        media.transition_to(status)
    body = error(add(shop, media), 409, "media_not_ready")
    assert body["details"] == {"status": status}
    assert captions(listing(shop, shop.owner)) == []


def test_a_failed_media_is_refused():
    shop = ShopFactory()
    media = MediaFactory(owner=shop.owner)
    media.transition_to(Media.Status.FAILED)
    error(add(shop, media), 422, "media_failed")


def test_unknown_foreign_and_deleted_media_give_the_same_answer():
    shop = ShopFactory()
    foreign = ReadyMediaFactory()
    deleted = ready(shop)
    deleted.transition_to(Media.Status.DELETED)
    client = client_for(shop.owner)
    bodies = [
        error(client.post(url(shop), {"media_id": str(pk)}, format="json"), 404, "media_not_found")
        for pk in (uuid.uuid4(), foreign.pk, deleted.pk)
    ]
    assert bodies[0] == bodies[1] == bodies[2]


def test_adding_the_same_media_again_is_safe_to_retry():
    shop = ShopFactory()
    media = ready(shop)
    first = add(shop, media, caption="Table")
    again = add(shop, media, caption="Table")
    assert (first.status_code, again.status_code) == (201, 200)
    assert again.json() == first.json()
    assert captions(listing(shop, shop.owner)) == ["Table"]


def test_a_media_already_in_the_gallery_with_another_caption_is_refused():
    shop = ShopFactory()
    media = ready(shop)
    add(shop, media, caption="Table")
    error(add(shop, media, caption="Chaise"), 409, "media_already_used")
    assert captions(listing(shop, shop.owner)) == ["Table"]


# ------------------------------------------------------------------ légende et saisies
def test_caption_of_200_characters_is_accepted_and_201_refused():
    shop = ShopFactory()
    assert add(shop, caption="x" * 200).status_code == 201
    body = error(add(shop, caption="x" * 201), 400, "validation_error")
    assert "caption" in body["details"]


@pytest.mark.parametrize("caption", ["a\x00b", "a\x07b", "a\x1b[31m", 12, None, ["a"]])
def test_caption_must_be_plain_text(caption):
    shop = ShopFactory()
    body = error(add(shop, caption=caption), 400, "validation_error")
    assert "caption" in body["details"]


def test_markup_is_kept_as_literal_text():
    shop = ShopFactory()
    assert add(shop, caption="<b>Porte</b>").json()["caption"] == "<b>Porte</b>"


def test_line_breaks_are_collapsed():
    shop = ShopFactory()
    assert add(shop, caption="Porte\n\ten bois").json()["caption"] == "Porte en bois"


def test_phone_numbers_are_masked_in_the_caption():
    shop = ShopFactory()
    response = add(shop, caption="Pour Fatou 622 12 34 56, 250 000 GNF")
    assert response.json()["caption"] == "Pour Fatou [PHONE], 250 000 GNF"


def test_masking_never_exceeds_the_caption_length():
    shop = ShopFactory()
    response = add(shop, caption="x" * 185 + " token=abc def")
    assert response.status_code == 201, response.content
    assert len(response.json()["caption"]) <= 200


@pytest.mark.parametrize(
    "body", [{}, {"media_id": "pas-un-uuid"}, {"media_id": str(uuid.uuid4()), "position": 3}]
)
def test_invalid_add_requests(body):
    shop = ShopFactory()
    response = client_for(shop.owner).post(url(shop), body, format="json")
    error(response, 400, "validation_error")


# ------------------------------------------------------------------ limite de 30
def fill(shop, count: int) -> None:
    for index in range(count):
        assert add(shop, caption=str(index)).status_code == 201


def test_the_thirtieth_realization_is_accepted_and_the_next_refused():
    shop = ShopFactory()
    fill(shop, 30)
    body = error(add(shop), 400, "realization_limit")
    assert body["details"] == {"max": 30}
    response = listing(shop, shop.owner)
    assert len(captions(response)) == 30
    assert response.json()["next"] is None


def test_retrying_the_thirtieth_addition_is_not_a_limit_error():
    shop = ShopFactory()
    fill(shop, 29)
    media = ready(shop)
    assert add(shop, media).status_code == 201
    assert add(shop, media).status_code == 200


# ------------------------------------------------------------------ états de la vitrine
def test_a_closed_shop_refuses_new_realizations():
    shop = ActiveShopFactory()
    shop.transition_to("closed")
    error(add(shop), 409, "invalid_transition")


def test_a_suspended_shop_gallery_is_only_visible_to_its_owner():
    shop = ActiveShopFactory()
    add(shop, caption="a")
    shop.transition_to("suspended")
    error(listing(shop), 404, "not_found")
    assert captions(listing(shop, shop.owner)) == ["a"]
    assert add(shop).status_code == 201


@pytest.mark.parametrize("state", ["registered", "closed"])
def test_an_unpublished_gallery_looks_like_an_unknown_shop(state):
    shop = ShopFactory()
    add(shop)
    if state == "closed":
        shop.transition_to(state)
    unknown = client_for(None).get(shop_url(999_999, "realizations/"))
    for user in (None, make_pro(OTHER_PHONE)):
        response = listing(shop, user)
        assert (response.status_code, response.content) == (404, unknown.content)


# ------------------------------------------------------------------ accès
def test_anonymous_can_read_an_active_gallery_but_not_write():
    shop = ActiveShopFactory()
    add(shop, caption="a")
    assert captions(listing(shop)) == ["a"]
    response = add(shop, client=client_for(None))
    assert response.status_code == 401


def test_third_party_cannot_add_to_a_public_gallery():
    shop = ActiveShopFactory()
    other = make_pro(OTHER_PHONE)
    media = ReadyMediaFactory(owner=other)
    error(add(shop, media, client=client_for(other)), 403, "not_owner")
    assert captions(listing(shop)) == []


def test_third_party_learns_nothing_about_an_unpublished_shop():
    shop = ShopFactory()
    other = client_for(make_pro(OTHER_PHONE))
    unknown = other.post(shop_url(999_999, "realizations/"), {}, format="json")
    for body in ({}, {"media_id": str(uuid.uuid4())}):
        response = other.post(url(shop), body, format="json")
        assert (response.status_code, response.content) == (404, unknown.content)


# ------------------------------------------------------------------ requêtes
@pytest.mark.parametrize("count", [1, 12])
def test_listing_uses_a_constant_number_of_queries(count, django_assert_num_queries):
    shop = ActiveShopFactory()
    fill(shop, count)
    with django_assert_num_queries(3):  # vitrine, réalisations, médias
        assert len(captions(listing(shop))) == count


def test_the_gallery_can_be_walked_with_the_cursor():
    shop = ActiveShopFactory()
    fill(shop, 7)
    client = client_for(None)
    seen, address = [], f"{url(shop)}?limit=3"
    while address:
        body = client.get(address).json()
        seen += [item["caption"] for item in body["results"]]
        address = body["next"]
    assert seen == [str(n) for n in range(7)]
