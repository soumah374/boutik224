"""Courses et paiement tardif (BE-048). Tests de contrôle, écrits après le code."""

from datetime import timedelta

import pytest
from django.utils import timezone
from freezegun import freeze_time

from apps.listings import listing_services
from apps.payments import boosts, services
from apps.referentials.tests.factories import CommuneFactory

from .boost_helpers import T0, confirm, day, deliver_paid, order_for, reload, reload_order
from .helpers import published_listing
from .threads import meeting, together


@pytest.mark.django_db
def test_a_late_payment_still_gets_its_boost():
    with freeze_time(T0):
        listing = published_listing()
        order = order_for(listing, CommuneFactory())
    with freeze_time(day(0, hours=1)):
        services.expire_due_orders()
        order.refresh_from_db()
        confirm(order)
        deliver_paid(order)

    assert reload_order(order).paid_late is True
    assert reload(listing).boosted_until == day(7, hours=1)


@pytest.mark.django_db(transaction=True)
def test_a_suspension_during_the_activation_never_leaves_a_running_clock(monkeypatch):
    listing = published_listing()
    order = order_for(listing, CommuneFactory())
    confirm(order)
    selectors = listing_services.selectors
    monkeypatch.setattr(selectors, "locked_listing", meeting(selectors.locked_listing))

    outcomes = together(
        lambda: boosts.activate_boost(order.pk),
        lambda: listing_services.suspend_listing(listing.pk),
    )

    assert [o for o in outcomes if isinstance(o, Exception)] == []
    listing, order = reload(listing), reload_order(order)
    assert listing.status == "suspended"
    if order.status == "paid":  # suspension passée la première : la commande attend
        assert listing.boosted_until is None
    else:  # boost démarré, puis arrêté
        assert listing.boost_paused_at is not None
        assert listing.boosted_until > timezone.now() + timedelta(days=6)
