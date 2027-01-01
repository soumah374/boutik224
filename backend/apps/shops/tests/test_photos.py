"""Photos de la vitrine (BE-077) : une photo désigne un média réellement envoyé."""

import uuid

import pytest

from apps.accounts.models import User
from apps.listings.models import Media
from apps.listings.tests.factories import MediaFactory, ReadyMediaFactory
from apps.shops.models import ShopPhoto

from .factories import ActiveShopFactory, ShopFactory
from .helpers import OTHER_PHONE, client_for, make_pro, shop_url

pytestmark = pytest.mark.django_db


def url(shop, suffix: str = "") -> str:
    return shop_url(shop.pk, f"photos/{suffix}")


def ready(shop, **kwargs):
    return ReadyMediaFactory(owner=shop.owner, **kwargs)


def add(shop, media=None, client=None):
    media = media or ready(shop)
    client = client or client_for(shop.owner)
    return client.post(url(shop), {"media_id": str(media.pk)}, format="json")


def error(response, status: int, code: str) -> dict:
    assert response.status_code == status, response.content
    body = response.json()
    assert body["code"] == code, body
    assert set(body) == {"code", "message", "details"}
    return body


# ------------------------------------------------------------------ rattachement
def test_the_owner_attaches_a_ready_media():
    shop = ShopFactory()
    media = ready(shop)

    response = add(shop, media)

    assert response.status_code == 201, response.content
    assert response.json()["id"] == ShopPhoto.objects.get(shop=shop, media_id=media.pk).pk


@pytest.mark.parametrize("status", [Media.Status.PENDING, Media.Status.UPLOADED])
def test_a_media_still_being_processed_is_refused(status):
    shop = ShopFactory()
    media = MediaFactory(owner=shop.owner)
    if status == Media.Status.UPLOADED:
        media.transition_to(status)

    body = error(add(shop, media), 409, "media_not_ready")

    assert body["details"] == {"status": status}
    assert not ShopPhoto.objects.exists()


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
    assert not ShopPhoto.objects.exists()


def test_adding_the_same_media_again_is_safe_to_retry():
    shop = ShopFactory()
    media = ready(shop)

    first, again = add(shop, media), add(shop, media)

    assert (first.status_code, again.status_code) == (201, 200)
    assert again.json() == first.json()
    assert ShopPhoto.objects.filter(shop=shop).count() == 1


def test_a_media_of_the_gallery_can_also_be_a_shop_photo():
    shop = ShopFactory()
    media = ready(shop)
    client = client_for(shop.owner)
    gallery = shop_url(shop.pk, "realizations/")
    assert client.post(gallery, {"media_id": str(media.pk)}, format="json").status_code == 201

    assert add(shop, media).status_code == 201


def test_ten_photos_at_most_and_the_tenth_can_be_retried():
    shop = ShopFactory()
    for _ in range(9):
        assert add(shop).status_code == 201
    tenth = ready(shop)
    assert add(shop, tenth).status_code == 201
    assert add(shop, tenth).status_code == 200

    body = error(add(shop), 400, "photo_limit")

    assert body["details"] == {"max": 10}
    assert ShopPhoto.objects.filter(shop=shop).count() == 10


# ------------------------------------------------------------------ corps de la demande
@pytest.mark.parametrize("extra", [{}, {"media_id": str(uuid.uuid4())}])
def test_the_free_key_is_refused_with_an_explanation(extra):
    shop = ShopFactory()
    body = {"key": f"shops/{shop.pk}/facade.jpg", **extra}

    response = client_for(shop.owner).post(url(shop), body, format="json")

    refused = error(response, 400, "validation_error")
    assert "media_id" in refused["details"]["key"][0]
    assert not ShopPhoto.objects.exists()


@pytest.mark.parametrize(
    "body", [{}, {"media_id": "pas-un-uuid"}, {"media_id": str(uuid.uuid4()), "position": 3}]
)
def test_invalid_add_requests(body):
    shop = ShopFactory()

    response = client_for(shop.owner).post(url(shop), body, format="json")

    error(response, 400, "validation_error")


# ------------------------------------------------------------------ accès et états
def test_a_closed_shop_refuses_new_photos():
    shop = ActiveShopFactory()
    shop.transition_to("closed")

    error(add(shop), 409, "invalid_transition")


def test_only_the_owner_adds_a_photo():
    shop = ActiveShopFactory()
    other = make_pro(OTHER_PHONE)

    error(add(shop, ReadyMediaFactory(owner=other), client=client_for(other)), 403, "not_owner")
    assert add(shop, client=client_for(None)).status_code == 401


@pytest.mark.parametrize("role", [User.Role.CLIENT, User.Role.AMBASSADOR])
def test_an_owner_who_is_no_longer_professional_cannot_add(role):
    """Le rôle est relu en base : la session peut le croire encore professionnel."""
    shop = ShopFactory()
    media, client = ready(shop), client_for(shop.owner)
    User.objects.filter(pk=shop.owner_id).update(role=role)

    error(add(shop, media, client=client), 403, "not_professional")
    assert not ShopPhoto.objects.exists()
