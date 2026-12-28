"""Données communes aux tests des paiements."""

import uuid

from apps.listings import listing_services
from apps.listings.tests.factories import ListingFactory
from apps.referentials.tests.factories import CommuneFactory

from .factories import TariffFactory

ORDERS_URL = "/api/v1/payments/orders/"


def published_listing():
    listing = ListingFactory()
    return listing_services.publish_listing(listing.shop.owner, listing.pk)


def boost_request(listing, commune=None, **changes):
    commune = commune or CommuneFactory()
    body = {
        "product": "listing_boost",
        "listing_id": listing.pk,
        "duration_days": 7,
        "commune": commune.code,
        "operator": "orange_money",
    }
    return {**body, **changes}


def post_order(client, body, key=None):
    return client.post(
        ORDERS_URL, body, format="json", HTTP_IDEMPOTENCY_KEY=str(key or uuid.uuid4())
    )


def priced_listing_and_client(client, amount=1_000):
    TariffFactory(amount=amount)
    listing = published_listing()
    client.force_authenticate(listing.shop.owner)
    return listing
