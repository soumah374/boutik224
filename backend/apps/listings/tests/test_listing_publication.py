"""Publication (BE-024, Séquence 3.2) : miniatures, événements et reprise."""

import threading
from datetime import timedelta

import pytest
from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone
from freezegun import freeze_time

from apps.core.models import OutboxEvent
from apps.listings import listing_services, services, storage, tasks
from apps.listings.models import Listing, Media
from apps.shops import services as shop_services
from apps.shops.models import Shop
from apps.shops.tests.factories import ActiveShopFactory, ShopFactory

from .helpers import client_for, make_image_bytes
from .listing_helpers import (
    LISTINGS_URL,
    deliver,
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


def draft(client, *photos, **overrides) -> int:
    body = payload(photos=[str(item.pk) for item in photos], **overrides)
    response = client.post(LISTINGS_URL, body, format="json")
    assert response.status_code == 201, response.json()
    return response.json()["id"]


def publish(client, listing_id):
    return client.post(listing_url(listing_id, "publish/"))


def state_of(listing_id) -> tuple[str, str]:
    listing = Listing.objects.get(pk=listing_id)
    return listing.status, listing.publication_error


def finish(item: Media, target: str = "ready") -> None:
    """Fin du traitement d'un média, avec l'événement qu'écrit le worker."""
    with transaction.atomic():
        item.transition_to(target)
        OutboxEvent.objects.create(event_type=f"media.{target}", payload={"media_id": str(item.pk)})


@pytest.mark.parametrize("photos", [0, 2])
def test_nothing_to_wait_for_publishes_at_once(shop, client, photos):
    listing_id = draft(client, *[media(shop.owner) for _ in range(photos)])

    response = publish(client, listing_id)

    assert response.status_code == 200
    assert response.json()["status"] == "published"
    assert response.json()["published_at"] is not None
    assert published_events() == [{"version": 1, "listing_id": listing_id, "shop_id": shop.pk}]


def test_publication_waits_for_every_thumbnail(shop, client):
    first, second = media(shop.owner, "uploaded"), media(shop.owner, "uploaded")
    listing_id = draft(client, first, second)

    assert publish(client, listing_id).json()["status"] == "processing"
    finish(first)
    deliver("media.ready")
    assert state_of(listing_id) == ("processing", "")
    assert published_events() == []

    finish(second)
    deliver("media.ready")
    assert state_of(listing_id) == ("published", "")
    assert len(published_events()) == 1


def test_a_message_delivered_twice_publishes_once(shop, client):
    item = media(shop.owner, "uploaded")
    listing_id = draft(client, item)
    publish(client, listing_id)
    finish(item)

    deliver("media.ready", times=2)
    listing_services.on_media_settled(item.pk)  # même message sous un autre identifiant

    assert state_of(listing_id) == ("published", "")
    assert len(published_events()) == 1


def test_a_message_arriving_before_the_request_changes_nothing(shop, client):
    item = media(shop.owner, "uploaded")
    listing_id = draft(client, item)
    finish(item)

    deliver("media.ready")
    assert state_of(listing_id) == ("draft", "")

    assert publish(client, listing_id).json()["status"] == "published"


def test_a_failed_photo_sends_the_listing_back_to_draft(shop, client):
    good, bad = media(shop.owner, "uploaded"), media(shop.owner, "uploaded")
    listing_id = draft(client, good, bad)
    publish(client, listing_id)
    finish(bad, "failed")
    finish(good)

    deliver("media.ready", "media.failed")

    assert state_of(listing_id) == ("draft", "media_failed")
    assert published_events() == []
    assert client.get(listing_url(listing_id)).json()["publication_error"] == "media_failed"


def test_the_listing_can_be_published_again_once_the_photo_is_replaced(shop, client):
    bad = media(shop.owner, "uploaded")
    listing_id = draft(client, bad)
    publish(client, listing_id)
    finish(bad, "failed")
    deliver("media.failed")

    refused = publish(client, listing_id)
    assert state_of(listing_id) == ("draft", "media_failed")
    client.patch(listing_url(listing_id), {"photos": [str(media(shop.owner).pk)]}, format="json")

    assert refused.json()["status"] == "draft"
    assert publish(client, listing_id).json()["status"] == "published"
    assert state_of(listing_id) == ("published", "")


def test_replacing_the_awaited_photo_publishes(shop, client):
    slow = media(shop.owner, "uploaded")
    listing_id = draft(client, slow)
    publish(client, listing_id)

    response = client.patch(
        listing_url(listing_id), {"photos": [str(media(shop.owner).pk)]}, format="json"
    )

    assert response.json()["status"] == "published"
    finish(slow)
    deliver("media.ready")
    assert len(published_events()) == 1


def test_a_photo_added_during_processing_is_awaited(shop, client):
    first, late = media(shop.owner, "uploaded"), media(shop.owner, "uploaded")
    listing_id = draft(client, first)
    publish(client, listing_id)
    client.patch(listing_url(listing_id), {"photos": [str(first.pk), str(late.pk)]}, format="json")
    finish(first)
    deliver("media.ready")

    assert state_of(listing_id) == ("processing", "")


@pytest.mark.parametrize("state", ["processing", "published", "boosted"])
def test_asking_again_changes_nothing(shop, client, state):
    listing_id = draft(client)
    force_status(listing_id, state)

    response = publish(client, listing_id)

    assert (response.status_code, response.json()["status"]) == (200, state)
    assert published_events() == []


@pytest.mark.parametrize("state", ["suspended", "archived"])
def test_publication_is_refused_from_other_states(client, state):
    listing_id = draft(client)
    force_status(listing_id, state)

    response = publish(client, listing_id)

    assert (response.status_code, response.json()["code"]) == (409, "invalid_transition")
    assert state_of(listing_id)[0] == state


@pytest.mark.parametrize("shop_state", ["registered", "suspended"])
def test_publication_requires_a_public_shop(s3, shop_state):
    if shop_state == "registered":
        shop = ShopFactory()
    else:
        shop = ActiveShopFactory()
        shop_services.suspend_shop(shop.pk)
    client = client_for(shop.owner)
    listing_id = draft(client)

    response = publish(client, listing_id)

    assert (response.status_code, response.json()["code"]) == (409, "shop_not_active")
    assert response.json()["details"] == {"status": shop_state}
    assert state_of(listing_id) == ("draft", "")


def test_only_the_owner_publishes(shop, client):
    listing_id = draft(client)
    other = client_for(ActiveShopFactory().owner)

    assert publish(other, listing_id).status_code == 404
    assert publish(client_for(None), listing_id).status_code == 401
    assert state_of(listing_id) == ("draft", "")


def test_the_worker_announces_a_ready_media_and_the_listing_follows(shop, client):
    item = media(shop.owner, "uploaded")
    storage.get_storage().put(item.original_key, make_image_bytes(), content_type="image/jpeg")
    listing_id = draft(client, item)
    publish(client, listing_id)

    services.process_media(item.pk)
    deliver("media.ready")

    assert state_of(listing_id) == ("published", "")


def test_the_worker_announces_a_failed_media(shop, client):
    item = media(shop.owner, "uploaded")  # aucun fichier : le worker le refuse
    listing_id = draft(client, item)
    publish(client, listing_id)

    services.process_media(item.pk)
    deliver("media.failed")

    assert state_of(listing_id) == ("draft", "media_failed")


def test_a_lost_message_is_caught_up(shop, client):
    item = media(shop.owner, "uploaded")
    listing_id = draft(client, item)
    publish(client, listing_id)
    item.transition_to("ready")  # aucun événement livré

    tasks.resume_processing_listings()

    assert state_of(listing_id) == ("published", "")
    assert len(published_events()) == 1


def test_a_processing_that_never_ends_returns_to_draft(shop, client):
    listing_id = draft(client, media(shop.owner, "uploaded"))
    publish(client, listing_id)
    hours = settings.LISTING_PROCESSING_TIMEOUT_HOURS

    with freeze_time(timezone.now() + timedelta(hours=hours, minutes=-1)):
        tasks.resume_processing_listings()
    assert state_of(listing_id) == ("processing", "")

    with freeze_time(timezone.now() + timedelta(hours=hours, minutes=1)):
        tasks.resume_processing_listings()
    assert state_of(listing_id) == ("draft", "media_timeout")


def test_one_failure_does_not_stop_the_catch_up(shop, client, monkeypatch, caplog):
    items = [media(shop.owner, "uploaded") for _ in range(2)]
    broken, fine = (draft(client, item) for item in items)
    for listing_id in (broken, fine):
        publish(client, listing_id)
    for item in items:
        item.transition_to("ready")
    settle = listing_services.settle_listing

    def flaky(listing_id):
        if listing_id == broken:
            raise RuntimeError("détail privé")
        settle(listing_id)

    monkeypatch.setattr(listing_services, "settle_listing", flaky)

    tasks.resume_processing_listings()

    assert state_of(fine) == ("published", "")
    assert f"listing={broken} error=RuntimeError" in caplog.text
    assert "détail privé" not in caplog.text


def test_the_catch_up_is_scheduled():
    scheduled = {entry["task"] for entry in settings.CELERY_BEAT_SCHEDULE.values()}

    assert tasks.resume_processing_listings.name in scheduled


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
def test_publication_and_worker_cannot_cross(shop, client):
    """La demande attend le worker qui tient le média : elle voit son état final."""
    item = media(shop.owner, "uploaded")
    listing_id = draft(client, item)

    with transaction.atomic():
        Media.objects.select_for_update().get(pk=item.pk)
        thread = in_thread(lambda: listing_services.publish_listing(shop.owner, listing_id))
        thread.join(timeout=1)
        assert thread.is_alive(), "la publication n'a pas attendu le verrou du média"
        item.transition_to("ready")
    thread.join(timeout=10)

    assert state_of(listing_id) == ("published", "")


@pytest.mark.django_db(transaction=True)
def test_a_message_waits_for_the_request_holding_the_listing(shop, client):
    item = media(shop.owner, "uploaded")
    listing_id = draft(client, item)
    item.transition_to("ready")

    with transaction.atomic():
        listing = Listing.objects.select_for_update().get(pk=listing_id)
        thread = in_thread(lambda: listing_services.on_media_settled(item.pk))
        thread.join(timeout=1)
        assert thread.is_alive(), "le message n'a pas attendu le verrou de l'annonce"
        listing.transition_to("processing", "owner")
    thread.join(timeout=10)

    assert state_of(listing_id) == ("published", "")


@pytest.mark.django_db(transaction=True)
def test_a_message_takes_every_listing_before_any_media(shop, client):
    """Ordre des verrous (annonces puis médias) : sinon une publication concurrente sur une
    autre annonce du même média provoquerait un interblocage."""
    item = media(shop.owner, "uploaded")
    first, second = draft(client, item), draft(client, item)
    publish(client, first)
    publish(client, second)
    item.transition_to("ready")

    def consume():  # comme la consommation d'événement : une seule transaction
        with transaction.atomic():
            listing_services.on_media_settled(item.pk)

    with transaction.atomic():
        Listing.objects.select_for_update().get(pk=second)
        thread = in_thread(consume)
        thread.join(timeout=1)
        assert thread.is_alive()
        # La publication de la seconde annonce pourrait encore verrouiller le média.
        Media.objects.select_for_update(nowait=True).get(pk=item.pk)
    thread.join(timeout=10)

    assert state_of(first) == ("published", "")
    assert state_of(second) == ("published", "")


def test_an_account_no_longer_professional_cannot_publish(shop, client):
    listing_id = draft(client)
    type(shop.owner).objects.filter(pk=shop.owner.pk).update(role="client")
    shop.owner.refresh_from_db()

    response = publish(client_for(shop.owner), listing_id)

    assert (response.status_code, response.json()["code"]) == (403, "not_professional")
    assert state_of(listing_id) == ("draft", "")


@pytest.mark.django_db(transaction=True)
def test_a_message_takes_the_media_of_all_its_listings_at_once(shop, client):
    """Médias verrouillés en une fois, dans l'ordre des identifiants : annonce par annonce, un
    message tenant le second média et attendant le premier s'interbloque avec une écriture qui
    attache les deux."""
    low, high = sorted((media(shop.owner, "uploaded") for _ in range(2)), key=lambda m: m.pk)
    alone, both = draft(client, high), draft(client, low, high)
    publish(client, alone)
    publish(client, both)
    high.transition_to("ready")

    def consume():
        with transaction.atomic():
            listing_services.on_media_settled(high.pk)

    with transaction.atomic():
        # Une écriture concurrente tient déjà le premier média...
        Media.objects.select_for_update().get(pk=low.pk)
        thread = in_thread(consume)
        thread.join(timeout=1)
        assert thread.is_alive()
        # ... et doit pouvoir prendre le second.
        Media.objects.select_for_update(nowait=True).get(pk=high.pk)
    thread.join(timeout=10)

    assert state_of(alone) == ("published", "")
    assert state_of(both) == ("processing", "")


def lose_the_shop(shop) -> None:
    shop_services.suspend_shop(shop.pk)


def close_the_shop(shop) -> None:
    Shop.objects.filter(pk=shop.pk).update(status=Shop.Status.CLOSED)


def lose_the_role(shop) -> None:
    type(shop.owner).objects.filter(pk=shop.owner.pk).update(role="client")


@pytest.mark.parametrize(
    ("change", "error"),
    [
        (lose_the_shop, "shop_not_active"),
        (close_the_shop, "shop_not_active"),
        (lose_the_role, "not_professional"),
    ],
)
@pytest.mark.parametrize("trigger", ["message", "catch_up"])
def test_conditions_are_checked_again_when_the_processing_ends(
    shop, client, change, error, trigger
):
    item = media(shop.owner, "uploaded")
    listing_id = draft(client, item)
    publish(client, listing_id)
    change(shop)
    finish(item)

    if trigger == "message":
        deliver("media.ready")
    else:
        tasks.resume_processing_listings()

    assert state_of(listing_id) == ("draft", error)
    assert published_events() == []


def test_the_listing_can_be_published_once_the_shop_is_back(shop, client):
    item = media(shop.owner, "uploaded")
    listing_id = draft(client, item)
    publish(client, listing_id)
    shop_services.suspend_shop(shop.pk)
    finish(item)
    deliver("media.ready")
    assert client.get(listing_url(listing_id)).json()["publication_error"] == "shop_not_active"

    shop_services.reinstate_shop(shop.pk)

    assert publish(client, listing_id).json()["status"] == "published"
    assert state_of(listing_id) == ("published", "")
    assert len(published_events()) == 1
