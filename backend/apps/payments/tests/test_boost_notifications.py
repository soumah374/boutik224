"""Le propriétaire est prévenu du démarrage de son boost, ou du remboursement à venir (BE-048)."""

import uuid

import pytest

from apps.core.events import handlers_for
from apps.core.models import OutboxEvent
from apps.core.notifications.models import Notification
from apps.listings import listing_services
from apps.referentials.tests.factories import CommuneFactory

from .boost_helpers import confirm, deliver_paid, order_for
from .helpers import published_listing

pytestmark = pytest.mark.django_db


def relay(event_type: str, times: int = 1) -> None:
    for event in OutboxEvent.objects.filter(event_type=event_type):
        for _ in range(times):
            for handler in handlers_for(event_type):
                handler(str(uuid.uuid4()), event.payload)


@pytest.mark.parametrize(
    ("removed", "event_type", "template"),
    [
        (False, "payment.boost_activated", "boost_started"),
        (True, "payment.boost_refund_due", "boost_refund_due"),
    ],
)
def test_the_owner_is_told_once(removed, event_type, template):
    listing = published_listing()
    order = order_for(listing, CommuneFactory())
    confirm(order)
    if removed:
        listing_services.delete_listing(listing.shop.owner, listing.pk)

    deliver_paid(order)
    deliver_paid(order)
    relay(event_type, times=2)

    events = OutboxEvent.objects.filter(event_type=event_type)
    assert [event.payload for event in events] == [{"version": 1, "order_id": order.pk}]
    notification = Notification.objects.get()
    assert (notification.user_id, notification.template) == (order.buyer_id, template)
