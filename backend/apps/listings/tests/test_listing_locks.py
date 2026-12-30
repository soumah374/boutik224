"""Verrous du cycle de vie (BE-024) : une écriture attend celle qui est en cours, puis décide
d'après l'état validé (vraie base, threads)."""

import threading
from collections.abc import Callable

import pytest
from django.db import connection, transaction

from apps.accounts.models import User
from apps.core.exceptions import DomainError
from apps.listings import listing_services
from apps.listings.models import Listing, ListingPhoto, Media
from apps.shops.tests.factories import ActiveShopFactory

from .helpers import client_for
from .listing_helpers import LISTINGS_URL, force_status, media, payload

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def shop(s3):
    return ActiveShopFactory()


def make(shop, state: str = "draft") -> int:
    response = client_for(shop.owner).post(LISTINGS_URL, payload(), format="json")
    listing_id = response.json()["id"]
    force_status(listing_id, state)
    return listing_id


def start(work: Callable[[], object], setup: str = "") -> tuple[threading.Thread, list[str]]:
    """Lance `work` sur sa propre connexion et note son issue (code d'erreur métier compris)."""
    outcome: list[str] = []

    def run() -> None:
        try:
            if setup:
                with connection.cursor() as cursor:
                    cursor.execute(setup)
            work()
            outcome.append("done")
        except DomainError as error:
            outcome.append(error.code)
        except Exception as error:  # noqa: BLE001 - remonté dans l'assertion
            outcome.append(type(error).__name__)
        finally:
            connection.close()

    thread = threading.Thread(target=run)
    thread.start()
    return thread, outcome


def assert_waiting(thread: threading.Thread) -> None:
    thread.join(timeout=1)
    assert thread.is_alive(), "l'écriture n'a pas attendu le verrou"


def test_a_sale_cannot_overwrite_a_suspension_in_progress(shop):
    """Verrou de `locked_listing` : sinon « vendue » écraserait « suspendue », puis l'annonce
    se republierait."""
    listing_id = make(shop, "published")
    owner = User.objects.get(pk=shop.owner.pk)

    with transaction.atomic():
        listing_services.suspend_listing(listing_id)
        thread, outcome = start(lambda: listing_services.mark_sold(owner, listing_id))
        assert_waiting(thread)
    thread.join(timeout=10)

    assert outcome == ["invalid_transition"]
    assert Listing.objects.get(pk=listing_id).status == "suspended"


@pytest.mark.parametrize("action", ["archive", "update"])
def test_a_suspension_in_progress_already_freezes_the_listing(shop, action):
    """BE-024-a : archiver ou modifier attend la suspension, puis est refusé. Sinon l'annonce
    suspendue finirait archivée, définitivement."""
    listing_id = make(shop, "published")
    owner = User.objects.get(pk=shop.owner.pk)
    work = {
        "archive": lambda: listing_services.archive_listing(owner, listing_id),
        "update": lambda: listing_services.update_listing(owner, listing_id, title="Autre titre"),
    }[action]

    with transaction.atomic():
        listing_services.suspend_listing(listing_id)
        thread, outcome = start(work)
        assert_waiting(thread)
    thread.join(timeout=10)

    assert outcome == ["listing_suspended"]
    listing = Listing.objects.get(pk=listing_id)
    assert (listing.status, listing.title == "Autre titre") == ("suspended", False)


def test_a_photo_refused_meanwhile_is_not_attached(shop):
    """Verrou des médias à l'attachement : l'état lu est celui que le worker a validé."""
    listing_id = make(shop)
    item = media(shop.owner, "uploaded")
    owner = User.objects.get(pk=shop.owner.pk)

    with transaction.atomic():
        Media.objects.select_for_update().get(pk=item.pk).transition_to("failed")
        thread, outcome = start(
            lambda: listing_services.update_listing(owner, listing_id, photos=[item.pk])
        )
        assert_waiting(thread)
    thread.join(timeout=10)

    assert outcome == ["media_failed"]
    assert not ListingPhoto.objects.filter(listing_id=listing_id).exists()


def test_the_erasure_locks_the_listings_in_identifier_order(shop):
    """Verrou de `locked_listings_of_owner` : même ordre que les autres écritures, quel que soit
    l'ordre physique des lignes. Sinon interblocage avec un message qui tient la première."""
    first, second, third = (make(shop, "published") for _ in range(3))
    Listing.objects.filter(pk=first).update(title="déplacée en fin de table")
    # Parcours séquentiel imposé : l'ordre physique (2, 3, 1) diffère de celui des identifiants.
    sequential = "SET enable_indexscan = off; SET enable_bitmapscan = off"

    with transaction.atomic():
        Listing.objects.select_for_update().get(pk=first)
        thread, outcome = start(
            lambda: listing_services.erase_owner_listings(shop.owner.pk), setup=sequential
        )
        assert_waiting(thread)
        # La suppression attend la première annonce sans tenir les suivantes.
        Listing.objects.select_for_update(nowait=True).get(pk=second)
        Listing.objects.select_for_update(nowait=True).get(pk=third)
    thread.join(timeout=10)

    assert outcome == ["done"]
    assert not Listing.objects.filter(deleted_at__isnull=True).exists()
