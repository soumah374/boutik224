"""Ce que ferme la suspension d'un professionnel (BE-067)."""

from datetime import timedelta

import pytest
from freezegun import freeze_time

from apps.accounts import team_services
from apps.accounts.models import User
from apps.accounts.tests.factories import UserFactory
from apps.ambassadors.models import Commission
from apps.ambassadors.tests.factories import SHOP_POSITION, activate, make_ambassador
from apps.ambassadors.tests.factories import make_shop as make_referred_shop
from apps.ambassadors.tests.factories import refer
from apps.ambassadors import services as ambassador_services
from apps.core.events import handlers_for
from apps.core.models import OutboxEvent
from apps.listings import boost_services
from apps.listings.models import Listing
from apps.payments.tests.boost_helpers import T0, boosted, day, reload, sweep
from apps.trust.tests.helpers import client_for, make_client, scan, token_of

pytestmark = pytest.mark.django_db


def moderator():
    return UserFactory(role=User.Role.MODERATOR, is_staff=True)


def suspend(user):
    team_services.suspend_account(moderator(), user.pk, reason="Fraude.")


def reactivate(user):
    team_services.reactivate_account(moderator(), user.pk, reason="Erreur.")


def test_shop_listing_and_third_party_actions_are_closed(api_client):
    listing, _ = boosted()
    shop = listing.shop
    token = token_of(shop)
    client = make_client()

    suspend(shop.owner)

    assert api_client.get(f"/api/v1/shops/{shop.pk}/").status_code == 404
    assert api_client.get(f"/api/v1/listings/{listing.pk}/").status_code == 404
    assert api_client.get(f"/s/{shop.short_code}/").status_code == 404
    assert api_client.get("/api/v1/search/").json()["results"] == []
    assert scan(client, token).status_code == 400
    report = {"target": "shop", "target_id": shop.pk, "reason": "spam"}
    assert client_for(client).post("/api/v1/reports/", report, format="json").status_code == 404


def test_the_boost_stops_at_the_suspension_and_the_time_is_given_back():
    with freeze_time(T0):
        listing, _ = boosted(days=7)
        end = listing.boosted_until
    with freeze_time(day(2)):
        suspend(listing.shop.owner)
        assert reload(listing).boost_paused_at == day(2)
    with freeze_time(day(12)):
        sweep()
        reactivate(listing.shop.owner)
        sweep()
        current = reload(listing)
        assert current.status == Listing.Status.BOOSTED
        assert current.boosted_until == end + timedelta(days=10)
        assert boost_services.current_boost(listing.pk).paused is False


def test_no_commission_opens_for_a_suspended_owner_until_reactivation():
    ambassador = make_ambassador()
    shop = make_referred_shop()
    refer(ambassador, shop)
    activate(shop)
    suspend(shop.owner)

    ambassador_services.record_field_visit(ambassador.user, shop.pk, location=SHOP_POSITION)
    assert not Commission.objects.exists()

    reactivate(shop.owner)
    event = OutboxEvent.objects.get(event_type="account.reactivated")
    for handler in handlers_for("account.reactivated"):
        handler(str(event.event_id), event.payload)
    assert Commission.objects.count() == 1
