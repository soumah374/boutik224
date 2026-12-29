"""Actions sur le cycle de vie (BE-024) : annuler, vendre, remettre en vente, archiver,
supprimer (propriétaire), suspendre et rétablir (staff)."""

import pytest

from apps.accounts.tests.factories import UserFactory
from apps.listings import listing_selectors, listing_services
from apps.listings.errors import InvalidListingTransitionError, ListingHiddenError
from apps.listings.models import Listing, ListingPhoto
from apps.shops.tests.factories import ActiveShopFactory

from .helpers import client_for
from .listing_helpers import (
    LISTINGS_URL,
    force_status,
    listing_url,
    media,
    payload,
    published_events,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def shop(s3):
    return ActiveShopFactory()


@pytest.fixture
def client(shop):
    return client_for(shop.owner)


@pytest.fixture
def photo(shop):
    return media(shop.owner)


@pytest.fixture
def listing_id(client, photo):
    response = client.post(LISTINGS_URL, payload(photos=[str(photo.pk)]), format="json")
    return response.json()["id"]


def act(client, listing_id, action):
    return client.post(listing_url(listing_id, f"{action}/"))


def status_of(listing_id) -> str:
    return Listing.objects.get(pk=listing_id).status


ACTIONS = {
    # action : (origines autorisées, état d'arrivée)
    "sold": ({"published", "boosted"}, "sold"),
    "cancel-publication": ({"processing"}, "draft"),
    "archive": (
        {"draft", "processing", "published", "boosted", "sold", "expired"},
        "archived",
    ),
}


@pytest.mark.parametrize("state", Listing.Status.values)
@pytest.mark.parametrize("action", ACTIONS)
def test_each_action_from_each_state(client, listing_id, action, state):
    allowed, target = ACTIONS[action]
    force_status(listing_id, state)

    response = act(client, listing_id, action)

    if state in allowed or state == target:  # redemander est sans effet
        assert (response.status_code, response.json()["status"]) == (200, target)
        assert status_of(listing_id) == target
    else:
        frozen = (action, state) == ("archive", "suspended")  # BE-024-a
        code = "listing_suspended" if frozen else "invalid_transition"
        assert (response.status_code, response.json()["code"]) == (409, code)
        assert status_of(listing_id) == state


@pytest.mark.parametrize("state", ["sold", "expired"])
def test_a_sold_or_expired_listing_can_be_put_back_on_sale(client, listing_id, state):
    act(client, listing_id, "publish")
    force_status(listing_id, state)

    response = act(client, listing_id, "publish")

    assert response.json()["status"] == "published"
    assert len(published_events()) == 2  # deux publications, deux événements


@pytest.mark.parametrize("action", ["sold", "cancel-publication", "archive"])
def test_only_the_owner_acts(client, listing_id, action):
    act(client, listing_id, "publish")
    other = client_for(ActiveShopFactory().owner)

    refused = act(other, listing_id, action)

    assert (refused.status_code, refused.json()["code"]) == (403, "not_owner")
    assert act(client_for(None), listing_id, action).status_code == 401
    assert status_of(listing_id) == "published"


def test_a_third_party_learns_nothing_about_a_hidden_listing(listing_id):
    other = client_for(ActiveShopFactory().owner)

    for response in (
        act(other, listing_id, "sold"),
        act(other, listing_id, "archive"),
        other.delete(listing_url(listing_id)),
    ):
        assert (response.status_code, response.json()["code"]) == (404, "not_found")


def test_a_demoted_account_can_still_withdraw(shop, listing_id):
    type(shop.owner).objects.filter(pk=shop.owner.pk).update(role="client")
    shop.owner.refresh_from_db()

    assert act(client_for(shop.owner), listing_id, "archive").status_code == 200


@pytest.mark.parametrize("state", Listing.Status.values)
def test_the_owner_deletes_from_any_state(client, listing_id, photo, state):
    force_status(listing_id, state)

    response = client.delete(listing_url(listing_id))

    assert response.status_code == 204
    row = Listing.objects.get(pk=listing_id)
    assert (row.status, row.title, row.description) == ("archived", "", "")
    assert row.deleted_at is not None
    assert not ListingPhoto.objects.filter(listing_id=listing_id).exists()
    assert listing_selectors.media_ids_in_use([photo.pk]) == set()
    assert client.get(listing_url(listing_id)).status_code == 404
    assert client.delete(listing_url(listing_id)).status_code == 404
    assert client.patch(listing_url(listing_id), {"price": 1}, format="json").status_code == 404
    assert act(client, listing_id, "publish").status_code == 404


def test_only_the_owner_deletes(client, listing_id):
    act(client, listing_id, "publish")

    refused = client_for(ActiveShopFactory().owner).delete(listing_url(listing_id))

    assert (refused.status_code, refused.json()["code"]) == (403, "not_owner")
    assert client_for(None).delete(listing_url(listing_id)).status_code == 401
    assert client_for(UserFactory()).delete(listing_url(listing_id)).status_code == 403


@pytest.mark.parametrize("state", ["published", "boosted"])
def test_the_staff_suspends_and_reinstates(client, listing_id, state):
    act(client, listing_id, "publish")
    force_status(listing_id, state)

    listing_services.suspend_listing(listing_id)
    assert status_of(listing_id) == "suspended"
    assert act(client, listing_id, "publish").status_code == 409
    assert act(client, listing_id, "sold").status_code == 409

    listing_services.reinstate_listing(listing_id)
    assert status_of(listing_id) == "published"
    assert len(published_events()) == 1  # un rétablissement n'est pas une publication


@pytest.mark.parametrize("state", ["draft", "processing", "sold", "expired", "archived"])
def test_the_staff_suspends_only_public_listings(listing_id, state):
    force_status(listing_id, state)

    with pytest.raises(InvalidListingTransitionError):
        listing_services.suspend_listing(listing_id)


def test_a_boosted_listing_is_not_reinstated_by_the_staff(listing_id):
    force_status(listing_id, "boosted")

    with pytest.raises(InvalidListingTransitionError):
        listing_services.reinstate_listing(listing_id)


def test_the_staff_cannot_act_on_a_deleted_listing(client, listing_id):
    client.delete(listing_url(listing_id))

    with pytest.raises(ListingHiddenError):
        listing_services.suspend_listing(listing_id)
