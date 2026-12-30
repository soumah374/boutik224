"""BE-024-a : plafonds d'annonces et de publications, annonce suspendue figée."""

import re
import threading

import pytest
import redis
from django.db import connection, transaction
from django.test.utils import CaptureQueriesContext
from freezegun import freeze_time

from apps.listings import listing_selectors, listing_services
from apps.listings.errors import ListingLimitError
from apps.listings.models import Listing
from apps.shops.tests.factories import ActiveShopFactory

from .factories import ListingFactory
from .helpers import client_for
from .listing_helpers import LISTINGS_URL, force_status, listing_url, media, payload

pytestmark = pytest.mark.django_db


@pytest.fixture
def shop(s3):
    return ActiveShopFactory()


@pytest.fixture
def client(shop):
    return client_for(shop.owner)


def _create(client):
    return client.post(LISTINGS_URL, payload(), format="json")


def _publish(client, listing_id):
    return client.post(listing_url(listing_id, "publish/"))


# -------------------------------------------------------------- plafond d'annonces par vitrine
def test_the_default_limits_are_those_decided(settings):
    assert (settings.LISTING_MAX_PER_SHOP, settings.LISTING_PUBLISH_DAILY_LIMIT) == (100, 20)


def test_a_shop_has_a_maximum_number_of_listings(client, shop, settings):
    settings.LISTING_MAX_PER_SHOP = 2
    first = _create(client).json()["id"]
    archived = _create(client).json()["id"]
    client.post(listing_url(archived, "archive/"))

    refused = _create(client)

    assert (refused.status_code, refused.json()["code"]) == (409, "listing_limit")
    assert refused.json()["details"] == {"max": 2}
    assert Listing.objects.count() == 2
    assert client.delete(listing_url(first)).status_code == 204
    assert _create(client).status_code == 201


def test_the_maximum_is_per_shop(client, settings):
    settings.LISTING_MAX_PER_SHOP = 1
    ListingFactory()

    assert _create(client).status_code == 201


@pytest.mark.django_db(transaction=True)
def test_simultaneous_creations_respect_the_maximum(settings):
    settings.LISTING_MAX_PER_SHOP = 1
    owner = ActiveShopFactory().owner
    barrier, results = threading.Barrier(2), []

    def create():
        try:
            barrier.wait(timeout=10)
            listing_services.create_listing(owner, kind="service", title="Coiffure")
            results.append("ok")
        except ListingLimitError:
            results.append("limit")
        finally:
            connection.close()

    threads = [threading.Thread(target=create) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)

    assert sorted(results) == ["limit", "ok"]
    assert Listing.objects.count() == 1


# ---------------------------------------------------------- publications par jour et par vitrine
def test_publications_are_limited_per_day_and_per_shop(client, settings):
    settings.LISTING_PUBLISH_DAILY_LIMIT = 2
    with freeze_time("2026-01-05 12:00:00") as clock:
        ids = [_create(client).json()["id"] for _ in range(3)]
        assert [_publish(client, pk).status_code for pk in ids] == [200, 200, 429]
        refused = _publish(client, ids[2])
        assert refused.json()["code"] == "rate_limited"
        assert refused.headers["Retry-After"] == "86400"
        assert Listing.objects.get(pk=ids[2]).status == "draft"

        other = ListingFactory()
        assert _publish(client_for(other.shop.owner), other.pk).status_code == 200

        clock.tick(86_401)
        assert _publish(client, ids[2]).status_code == 200


def test_selling_and_publishing_again_counts(client, settings):
    settings.LISTING_PUBLISH_DAILY_LIMIT = 2
    pk = _create(client).json()["id"]
    statuses = []
    for _ in range(3):
        statuses.append(_publish(client, pk).status_code)
        client.post(listing_url(pk, "sold/"))

    assert statuses == [200, 200, 429]


def test_a_refused_or_repeated_request_is_not_counted(client, shop, settings):
    settings.LISTING_PUBLISH_DAILY_LIMIT = 2
    pk, other = (_create(client).json()["id"] for _ in range(2))
    assert [_publish(client, pk).status_code for _ in range(4)] == [200] * 4  # déjà publiée
    force_status(other, "suspended")
    assert [_publish(client, other).status_code for _ in range(4)] == [409] * 4
    type(shop).objects.filter(pk=shop.pk).update(status="suspended")
    force_status(other, "draft")
    assert [_publish(client, other).status_code for _ in range(4)] == [409] * 4
    type(shop).objects.filter(pk=shop.pk).update(status="active")

    assert _publish(client, other).status_code == 200


def test_without_redis_publishing_still_works(client, monkeypatch, caplog):
    def down(*args, **kwargs):
        raise redis.ConnectionError("down")

    monkeypatch.setattr(listing_services, "hit", down)

    assert _publish(client, _create(client).json()["id"]).status_code == 200
    assert "listing_publish_quota_unavailable" in caplog.text


# ------------------------------------------------------------------- annonce suspendue figée
def test_a_suspended_listing_is_only_deleted_by_its_owner(client, shop):
    photo = media(shop.owner)
    pk = client.post(LISTINGS_URL, payload(photos=[str(photo.pk)]), format="json").json()["id"]
    _publish(client, pk)
    listing_services.suspend_listing(pk)
    before = Listing.objects.get(pk=pk)

    for body in ({"title": "Autre"}, {"photos": []}, {"price": 1}, {}):
        response = client.patch(listing_url(pk), body, format="json")
        assert (response.status_code, response.json()["code"]) == (409, "listing_suspended")
    for action in ("archive/", "sold/", "publish/"):
        assert client.post(listing_url(pk, action)).status_code == 409

    after = Listing.objects.get(pk=pk)
    assert (after.title, after.status, after.refreshed_at) == (
        before.title,
        "suspended",
        before.refreshed_at,
    )
    assert after.photos.count() == 1
    assert client.get(listing_url(pk)).status_code == 200  # il voit ce qui lui est reproché
    assert client.delete(listing_url(pk)).status_code == 204
    assert client.get(listing_url(pk)).status_code == 404


def test_a_reinstated_listing_is_editable_again(client):
    pk = _create(client).json()["id"]
    _publish(client, pk)
    listing_services.suspend_listing(pk)
    listing_services.reinstate_listing(pk)

    assert client.patch(listing_url(pk), {"title": "Autre"}, format="json").status_code == 200


# --------------------------------------------------------------- réserves de la QA de BE-024
def test_listings_are_always_locked_in_the_same_order(shop):
    """Deux verrouillages groupés dans un ordre différent se bloqueraient l'un l'autre."""
    ids = [ListingFactory(shop=shop).pk for _ in range(3)]
    with CaptureQueriesContext(connection) as queries, transaction.atomic():
        listing_selectors.lock_listings(ids)
        listing_selectors.lock_listings_of_owner(shop.owner_id)

    locks = [q["sql"] for q in queries if "FOR UPDATE" in q["sql"]]
    assert len(locks) == 2
    # « 1 » : la seule colonne lue est l'identifiant.
    assert all(re.search(r'ORDER BY (1|"listings_listing"\."id") ASC', sql) for sql in locks)
