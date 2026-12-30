"""Expiration et archivage (BE-025, États 4.7)."""

import pytest
from freezegun import freeze_time

from apps.accounts.models import User
from apps.accounts.services import anonymize_account
from apps.listings import lifecycle_services, listing_services
from apps.listings.models import Listing, ListingPhoto
from apps.shops import services as shop_services

from .lifecycle_helpers import (
    T0,
    day,
    draft_at,
    lifecycle_events,
    published_at_time,
    status_of,
)
from .listing_helpers import active_shop, force_status, media

pytestmark = pytest.mark.django_db


@pytest.fixture
def shop(s3):
    return active_shop()


def run_at(when):
    with freeze_time(when):
        return lifecycle_services.apply_lifecycle()


# ------------------------------------------------------------------------------- expiration
@pytest.mark.parametrize(
    ("when", "expected"),
    [(day(59), "published"), (day(60, seconds=-1), "published"), (day(60), "expired")],
)
def test_a_listing_expires_after_sixty_days_without_update(shop, when, expected):
    listing_id = published_at_time(shop)

    run_at(when)

    assert status_of(listing_id) == expected


def test_a_boosted_listing_expires_too(shop):
    listing_id = published_at_time(shop)
    force_status(listing_id, "boosted")

    run_at(day(60))

    assert status_of(listing_id) == "expired"


@pytest.mark.parametrize("state", ["draft", "processing", "sold", "suspended", "archived"])
def test_other_states_never_expire(shop, state):
    listing_id = published_at_time(shop)
    force_status(listing_id, state)

    run_at(day(400))

    assert status_of(listing_id) == state


def test_a_deleted_listing_is_left_alone(shop):
    listing_id = published_at_time(shop)
    listing_services.delete_listing(shop.owner, listing_id)

    run_at(day(400))

    assert status_of(listing_id) == "archived"
    assert lifecycle_events("listing.expired") == []


# -------------------------------------------------------------- ce qui compte comme mise à jour
@pytest.mark.parametrize("changes", [{"price": 2000}, {"title": "Boubou"}, {"photos": []}])
def test_a_change_by_the_owner_restarts_the_delay(shop, changes):
    listing_id = published_at_time(shop)
    with freeze_time(day(30)):
        listing_services.update_listing(shop.owner, listing_id, **changes)

    run_at(day(89))
    assert status_of(listing_id) == "published"

    run_at(day(90))
    assert status_of(listing_id) == "expired"


def test_putting_back_on_sale_restarts_the_delay(shop):
    listing_id = published_at_time(shop)
    listing_services.mark_sold(shop.owner, listing_id)
    with freeze_time(day(100)):
        listing_services.publish_listing(shop.owner, listing_id)

    run_at(day(159))

    assert status_of(listing_id) == "published"


def test_the_delay_starts_when_the_publication_completes(shop):
    item = media(shop.owner, "uploaded")
    listing_id = draft_at(shop, photos=[item.pk])
    with freeze_time(T0):
        listing_services.publish_listing(shop.owner, listing_id)
    item.transition_to("ready")
    with freeze_time(day(1)):
        listing_services.settle_listing(listing_id)

    run_at(day(60))

    assert status_of(listing_id) == "published"


def _empty_change(shop, listing_id):
    listing_services.update_listing(shop.owner, listing_id)


def _publish_again(shop, listing_id):
    listing_services.publish_listing(shop.owner, listing_id)


def _moderation(shop, listing_id):
    listing_services.suspend_listing(listing_id)
    listing_services.reinstate_listing(listing_id)


def _end_of_boost(shop, listing_id):
    force_status(listing_id, "boosted")
    listing = Listing.objects.get(pk=listing_id)
    listing.transition_to("published", "system")


def _technical_write(shop, listing_id):
    Listing.objects.get(pk=listing_id).save()


@pytest.mark.parametrize(
    "write", [_empty_change, _publish_again, _moderation, _end_of_boost, _technical_write]
)
def test_other_writes_do_not_restart_the_delay(shop, write):
    listing_id = published_at_time(shop)
    with freeze_time(day(30)):
        write(shop, listing_id)

    run_at(day(60))

    assert status_of(listing_id) == "expired"


# -------------------------------------------------------------------- vitrine, compte
def test_a_hidden_shop_freezes_the_delays(shop):
    """Le propriétaire ne pourrait pas remettre en vente : rien ne change tant que la vitrine
    n'est pas active."""
    listing_id = published_at_time(shop)
    expired_id = published_at_time(shop)
    Listing.objects.filter(pk=expired_id).update(status="expired", status_changed_at=T0)
    shop_services.suspend_shop(shop.pk)

    run_at(day(400))
    assert (status_of(listing_id), status_of(expired_id)) == ("published", "expired")

    shop_services.reinstate_shop(shop.pk)
    run_at(day(401))
    assert (status_of(listing_id), status_of(expired_id)) == ("expired", "archived")


def test_a_disabled_account_neither_expires_nor_archives(shop):
    """BE-024-a : annonces masquées, délai gelé, pour les retrouver à la réactivation."""
    listing_id = published_at_time(shop)
    expired_id = published_at_time(shop)
    Listing.objects.filter(pk=expired_id).update(status="expired", status_changed_at=T0)
    User.objects.filter(pk=shop.owner.pk).update(is_active=False)

    run_at(day(60))
    run_at(day(400))

    assert (status_of(listing_id), status_of(expired_id)) == ("published", "expired")


def test_an_anonymised_account_gets_nothing(shop):
    published_at_time(shop)
    anonymize_account(shop.owner)

    run_at(day(400))

    assert lifecycle_events("listing.expired") == []
    assert lifecycle_events("listing.archived") == []


def test_listings_left_by_an_anonymised_account_get_no_event(shop):
    """Reste d'une suppression incomplète : ni changement d'état ni événement."""
    listing_id = published_at_time(shop)
    User.objects.filter(pk=shop.owner.pk).update(anonymized_at=T0)

    run_at(day(400))

    assert status_of(listing_id) == "published"
    assert lifecycle_events("listing.expired") == []


# ------------------------------------------------------------------------------ archivage
@pytest.mark.parametrize(
    ("when", "expected"),
    [(day(149), "expired"), (day(150, seconds=-1), "expired"), (day(150), "archived")],
)
def test_an_expired_listing_is_archived_ninety_days_later(shop, when, expected):
    listing_id = published_at_time(shop)
    run_at(day(60))

    run_at(when)

    assert status_of(listing_id) == expected


def test_a_first_run_does_not_archive_what_it_has_just_expired(shop):
    listing_id = published_at_time(shop)

    run_at(day(1000))

    assert status_of(listing_id) == "expired"


def test_archiving_keeps_the_content(shop):
    item = media(shop.owner)
    listing_id = published_at_time(shop, photos=[item.pk])
    run_at(day(60))

    run_at(day(150))

    listing = Listing.objects.get(pk=listing_id)
    assert (listing.title, listing.deleted_at) == ("Boubou", None)
    assert ListingPhoto.objects.filter(listing=listing).count() == 1


# --------------------------------------------------------------------- durées paramétrables
def test_changed_durations_are_applied(shop, settings):
    settings.LISTING_EXPIRY_DAYS = 10
    settings.LISTING_ARCHIVE_AFTER_DAYS = 20
    listing_id = published_at_time(shop)

    run_at(day(10))
    assert status_of(listing_id) == "expired"
    run_at(day(29))
    assert status_of(listing_id) == "expired"
    run_at(day(30))
    assert status_of(listing_id) == "archived"
