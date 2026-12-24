"""Suppression du compte (BE-024) : plus rien de public dès la réponse, contenu effacé."""

import threading
import uuid

import pytest
from django.db import connection, transaction

from apps.accounts import services as account_services
from apps.accounts.models import User
from apps.listings import listing_services
from apps.listings.errors import ListingAccountDeletedError
from apps.listings.models import Listing, ListingPhoto
from apps.shops.tests.factories import ActiveShopFactory

from .helpers import client_for
from .listing_helpers import (
    LISTINGS_URL,
    deliver,
    force_status,
    listing_url,
    media,
    payload,
    shop_listings_url,
)

pytestmark = pytest.mark.django_db

STATES = Listing.Status.values


def make(shop, state: str) -> int:
    body = payload(photos=[str(media(shop.owner).pk)])
    listing_id = client_for(shop.owner).post(LISTINGS_URL, body, format="json").json()["id"]
    force_status(listing_id, state)
    return listing_id


def test_nothing_stays_public_or_personal_once_the_account_is_deleted(s3):
    shop, other = ActiveShopFactory(), ActiveShopFactory()
    mine = [make(shop, state) for state in STATES]
    kept = make(other, "published")

    response = client_for(shop.owner).delete("/api/v1/me/")

    assert response.status_code == 204  # aucun événement livré à ce stade
    anonymous = client_for(None)
    assert {anonymous.get(listing_url(pk)).status_code for pk in mine} == {404}
    assert anonymous.get(shop_listings_url(shop.pk)).status_code == 404
    rows = Listing.objects.filter(pk__in=mine)
    assert set(rows.values_list("status", "title", "description", "publication_error")) == {
        ("archived", "", "", "")
    }
    assert not rows.filter(deleted_at__isnull=True).exists()
    assert not ListingPhoto.objects.filter(listing_id__in=mine).exists()
    assert anonymous.get(listing_url(kept)).status_code == 200


def test_a_late_media_message_publishes_nothing(s3):
    shop = ActiveShopFactory()
    item = media(shop.owner, "uploaded")
    body = payload(photos=[str(item.pk)])
    client = client_for(shop.owner)
    listing_id = client.post(LISTINGS_URL, body, format="json").json()["id"]
    client.post(listing_url(listing_id, "publish/"))
    account_services.anonymize_account(User.objects.get(pk=shop.owner.pk))

    listing_services.on_media_settled(item.pk)
    listing_services.resume_processing_listings()

    assert Listing.objects.get(pk=listing_id).status == "archived"


def test_the_event_erases_what_an_older_version_left(s3):
    """Déploiement progressif : suppression faite par un code qui ignore les annonces."""
    shop = ActiveShopFactory()
    listing_id = make(shop, "published")
    with transaction.atomic():
        from apps.core.outbox import publish_event

        publish_event("account.anonymized", {"user_id": shop.owner.pk})

    deliver("account.anonymized", times=2)

    listing = Listing.objects.get(pk=listing_id)
    assert (listing.status, listing.title) == ("archived", "")


def test_the_account_is_not_deleted_if_its_listings_cannot_be_erased(s3, monkeypatch):
    shop = ActiveShopFactory()
    make(shop, "published")

    def broken(user_id):
        raise RuntimeError("panne")

    monkeypatch.setattr(listing_services, "erase_owner_listings", broken)

    with pytest.raises(RuntimeError):
        account_services.anonymize_account(User.objects.get(pk=shop.owner.pk))

    assert User.objects.get(pk=shop.owner.pk).anonymized_at is None


@pytest.mark.django_db(transaction=True)
def test_a_creation_waits_for_a_deletion_in_progress(s3):
    shop = ActiveShopFactory()
    owner = User.objects.get(pk=shop.owner.pk)
    outcome: list[str] = []

    def create():
        try:
            listing_services.create_listing(owner, kind="service", title=str(uuid.uuid4().int)[:4])
            outcome.append("created")
        except ListingAccountDeletedError:
            outcome.append("deleted")
        finally:
            connection.close()

    with transaction.atomic():
        account_services.anonymize_account(User.objects.get(pk=shop.owner.pk))
        thread = threading.Thread(target=create)
        thread.start()
        thread.join(timeout=1)
        assert thread.is_alive(), "la création n'a pas attendu la suppression"
    thread.join(timeout=10)

    assert outcome == ["deleted"]
    assert not Listing.objects.exists()


@pytest.mark.django_db(transaction=True)
def test_the_deletion_takes_the_listings_before_the_shop(s3):
    """Ordre des verrous : une publication tient son annonce puis, à la seconde écriture de la
    ligne, PostgreSQL verrouille sa vitrine (clé étrangère). Si la suppression tenait déjà la
    vitrine en attendant l'annonce, les deux s'interbloqueraient."""
    shop = ActiveShopFactory()
    listing_id = make(shop, "published")

    def delete():
        try:
            account_services.anonymize_account(User.objects.get(pk=shop.owner.pk))
        finally:
            connection.close()

    with transaction.atomic():
        Listing.objects.select_for_update().get(pk=listing_id)
        thread = threading.Thread(target=delete)
        thread.start()
        thread.join(timeout=1)
        assert thread.is_alive(), "la suppression n'a pas attendu l'écriture en cours"
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1 FROM shops_shop WHERE id = %s FOR KEY SHARE NOWAIT", [shop.pk])
    thread.join(timeout=10)

    assert Listing.objects.get(pk=listing_id).status == "archived"


@pytest.mark.parametrize("count", [1, 150])
def test_the_erasure_costs_the_same_whatever_the_number_of_listings(
    s3, count, django_assert_num_queries
):
    shop = ActiveShopFactory()
    listings = Listing.objects.bulk_create(
        Listing(shop=shop, kind="service", title=f"Annonce {n}", status=STATES[n % len(STATES)])
        for n in range(count)
    )
    ListingPhoto.objects.bulk_create(  # plus de photos qu'un paquet de suppression de Django
        ListingPhoto(listing=listing, media_id=uuid.uuid4(), position=rank)
        for listing in listings
        for rank in range(2)
    )

    # Point de reprise, verrou des annonces, mise à jour, photos, fin.
    with django_assert_num_queries(5):
        listing_services.erase_owner_listings(shop.owner.pk)

    assert not Listing.objects.filter(deleted_at__isnull=True).exists()
    assert not Listing.objects.exclude(title="").exists()
    assert not ListingPhoto.objects.exists()


def test_the_erasure_only_dates_the_listings_it_archives(s3):
    shop = ActiveShopFactory()
    archived, published = make(shop, "archived"), make(shop, "published")
    before = dict(Listing.objects.values_list("pk", "status_changed_at"))

    listing_services.erase_owner_listings(shop.owner.pk)

    after = dict(Listing.objects.values_list("pk", "status_changed_at"))
    assert after[archived] == before[archived]
    assert after[published] > before[published]
