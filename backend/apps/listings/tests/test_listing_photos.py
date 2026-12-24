"""Photos d'une annonce (BE-024) : 5 au plus, ordre, propriété et état des médias."""

import threading
import uuid

import pytest
from django.db import connection, transaction

from apps.listings import listing_selectors, listing_services
from apps.listings.errors import ListingPhotoLimitError
from apps.listings.models import Listing, ListingPhoto
from apps.shops.tests.factories import ActiveShopFactory

from .helpers import client_for
from .listing_helpers import LISTINGS_URL, force_status, listing_url, media, payload

pytestmark = pytest.mark.django_db


@pytest.fixture
def shop(s3):
    return ActiveShopFactory()


@pytest.fixture
def client(shop):
    return client_for(shop.owner)


def ids(items) -> list[str]:
    return [str(item.pk) for item in items]


def create(client, photos, **overrides):
    return client.post(LISTINGS_URL, payload(photos=photos, **overrides), format="json")


def patch(client, listing_id, photos):
    return client.patch(listing_url(listing_id), {"photos": photos}, format="json")


def shown(response) -> list[str]:
    return [photo["media_id"] for photo in response.json()["photos"]]


def test_five_photos_are_kept_in_the_given_order(shop, client):
    items = [media(shop.owner) for _ in range(5)]

    response = create(client, ids(items))

    assert response.status_code == 201
    assert shown(response) == ids(items)
    first = response.json()["photos"][0]
    assert (first["position"], first["status"]) == (0, "ready")
    assert first["images"]["200"]["width"] == 200
    assert first["images"]["200"]["height"] == 150
    assert first["images"]["600"]["url"].endswith(f"/media/{items[0].pk}/600.webp")


def test_a_sixth_photo_is_refused(shop, client):
    response = create(client, ids([media(shop.owner) for _ in range(6)]))

    assert response.status_code == 400
    assert response.json()["code"] == "photo_limit"
    assert response.json()["details"] == {"max": 5}
    assert not Listing.objects.exists()


def test_the_new_list_replaces_the_old_one(shop, client):
    first, second, third = (media(shop.owner) for _ in range(3))
    listing_id = create(client, ids([first, second])).json()["id"]

    response = patch(client, listing_id, ids([third, first]))

    assert response.status_code == 200
    assert shown(response) == ids([third, first])
    assert shown(patch(client, listing_id, [])) == []


def test_a_change_without_photos_keeps_them(shop, client):
    item = media(shop.owner)
    listing_id = create(client, ids([item])).json()["id"]

    response = client.patch(listing_url(listing_id), {"price": 5}, format="json")

    assert shown(response) == ids([item])


def test_the_same_media_twice_is_refused(shop, client):
    item = media(shop.owner)

    response = create(client, ids([item, item]))

    assert response.status_code == 400
    assert "photos" in response.json()["details"]


@pytest.mark.parametrize("photos", [["pas-un-uuid"], "x", None, [None]])
def test_a_malformed_list_is_refused(client, photos):
    response = create(client, photos)

    assert response.status_code == 400
    assert "photos" in response.json()["details"]


def test_someone_elses_media_is_unknown(shop, client):
    other = ActiveShopFactory()

    for photos in (ids([media(other.owner)]), [str(uuid.uuid4())]):
        response = create(client, photos)
        assert (response.status_code, response.json()["code"]) == (404, "media_not_found")
    assert not Listing.objects.exists()


@pytest.mark.parametrize(
    ("state", "status", "code"),
    [
        ("pending", 409, "media_not_ready"),
        ("failed", 422, "media_failed"),
        ("deleted", 404, "media_not_found"),
    ],
)
def test_an_unusable_media_is_refused(shop, client, state, status, code):
    response = create(client, ids([media(shop.owner, state)]))

    assert (response.status_code, response.json()["code"]) == (status, code)


def test_a_draft_accepts_a_media_still_processing(shop, client):
    response = create(client, ids([media(shop.owner, "uploaded")]))

    assert response.status_code == 201
    assert response.json()["photos"][0]["status"] == "uploaded"
    assert response.json()["photos"][0]["images"] == {}


@pytest.mark.parametrize("state", ["published", "boosted", "suspended"])
def test_a_published_listing_takes_ready_photos_only(shop, client, state):
    old = media(shop.owner)
    listing_id = create(client, ids([old])).json()["id"]
    force_status(listing_id, state)

    response = patch(client, listing_id, ids([old, media(shop.owner, "uploaded")]))

    assert (response.status_code, response.json()["code"]) == (409, "media_not_ready")
    assert response.json()["details"] == {"status": "uploaded"}
    assert ListingPhoto.objects.filter(listing_id=listing_id).count() == 1
    assert patch(client, listing_id, ids([media(shop.owner)])).status_code == 200


def test_a_media_may_serve_several_listings_of_its_owner(shop, client):
    item = media(shop.owner)

    assert create(client, ids([item])).status_code == 201
    assert create(client, ids([item])).status_code == 201


def test_the_media_still_in_use_can_be_asked(shop, client):
    used, unused = media(shop.owner), media(shop.owner)
    create(client, ids([used]))

    assert listing_selectors.media_ids_in_use([used.pk, unused.pk]) == {used.pk}


def test_reading_photos_costs_the_same_with_one_or_five(shop, client, django_assert_num_queries):
    one = create(client, ids([media(shop.owner)])).json()["id"]
    five = create(client, ids([media(shop.owner) for _ in range(5)])).json()["id"]

    with django_assert_num_queries(6) as captured:
        client.get(listing_url(one))
    with django_assert_num_queries(len(captured.captured_queries)):
        client.get(listing_url(five))


def in_thread(work):
    def run():
        try:
            work()
        finally:
            connection.close()

    thread = threading.Thread(target=run)
    thread.start()
    return thread


@pytest.mark.django_db(transaction=True)
def test_a_replacement_waits_for_the_writer_holding_the_listing(shop, client):
    items = [media(shop.owner) for _ in range(3)]
    listing_id = create(client, ids(items[:2])).json()["id"]
    outcome: list[str] = []

    def replace():
        try:
            listing_services.update_listing(shop.owner, listing_id, photos=[items[2].pk])
            outcome.append("replaced")
        except ListingPhotoLimitError:  # pragma: no cover - ne doit pas arriver
            outcome.append("limit")

    with transaction.atomic():
        Listing.objects.select_for_update().get(pk=listing_id)
        thread = in_thread(replace)
        thread.join(timeout=1)
        assert thread.is_alive(), "le remplacement n'a pas attendu le verrou de l'annonce"
        ListingPhoto.objects.create(listing_id=listing_id, media_id=uuid.uuid4(), position=2)
    thread.join(timeout=10)

    assert outcome == ["replaced"]
    photos = ListingPhoto.objects.filter(listing_id=listing_id)
    assert list(photos.values_list("media_id", "position")) == [(items[2].pk, 0)]
