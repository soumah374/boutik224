"""BE-061 : le propriétaire est prévenu de l'expiration et de l'archivage (BE-025/M1)."""

import uuid

import pytest

from apps.accounts import services as account_services
from apps.core.models import Notification
from apps.listings import events
from apps.shops.tests.factories import ActiveShopFactory

pytestmark = pytest.mark.django_db

HANDLERS = [
    (events.on_listings_expired, "listing_expired"),
    (events.on_listings_archived, "listing_archived"),
]


def payload(shop_id, ids=(1, 2, 3)):
    return {"version": 1, "shop_id": shop_id, "listing_ids": list(ids)}


@pytest.mark.parametrize("handler, template", HANDLERS)
def test_the_owner_gets_one_grouped_notification_per_shop_and_batch(handler, template):
    shop = ActiveShopFactory()
    event_id = str(uuid.uuid4())

    handler(event_id, payload(shop.pk))
    handler(event_id, payload(shop.pk))  # événement rejoué

    row = Notification.objects.get()
    assert (row.user_id, row.template, row.context) == (shop.owner_id, template, {"count": 3})


def test_two_batches_give_two_notifications():
    shop = ActiveShopFactory()

    events.on_listings_expired(str(uuid.uuid4()), payload(shop.pk))
    events.on_listings_expired(str(uuid.uuid4()), payload(shop.pk, (4,)))

    assert Notification.objects.count() == 2


def test_an_unknown_shop_or_a_deleted_owner_is_ignored():
    shop = ActiveShopFactory()
    account_services.anonymize_account(shop.owner)

    events.on_listings_expired(str(uuid.uuid4()), payload(shop.pk))
    events.on_listings_expired(str(uuid.uuid4()), payload(10**9))

    assert not Notification.objects.exists()
