"""BE-068 (M1) : un compte remis en client ne commande ni ne paie un nouveau boost ; ce qui est
déjà engagé ou payé va à son terme."""

from typing import cast

import pytest
import responses

from apps.accounts import team_services
from apps.accounts.models import User
from apps.accounts.tests.factories import UserFactory
from apps.listings import boost_services
from apps.payments.models import PaymentOrder
from apps.referentials.tests.factories import CommuneFactory

from . import orange
from .boost_helpers import confirm, deliver_paid, order_for
from .helpers import ORDERS_URL, boost_request, post_order, published_listing

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _configured(settings):
    orange.configure(settings)


@pytest.fixture
def http():
    with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
        orange.mock_initiation(mock)
        yield mock


@pytest.fixture
def listing():
    return published_listing()


def demote(user) -> None:
    admin = cast(User, UserFactory(role=User.Role.ADMIN, is_staff=True, verified=True))
    team_services.set_public_role(admin, user.pk, User.Role.CLIENT, reason="x")


def pay(client, order):
    return client.post(f"{ORDERS_URL}{order.pk}/pay/")


def refused(response) -> None:
    assert response.status_code == 403, response.content
    assert response.json()["code"] == "not_professional"


def test_a_new_order_is_refused(api_client, listing):
    zone = CommuneFactory()
    order_for(listing, zone)
    PaymentOrder.objects.all().delete()
    demote(listing.shop.owner)
    api_client.force_authenticate(listing.shop.owner)  # l'instance garde le rôle d'avant

    refused(post_order(api_client, boost_request(listing, zone)))

    assert not PaymentOrder.objects.exists()


def test_an_order_not_yet_sent_to_the_operator_cannot_be_paid(api_client, listing, http):
    order = order_for(listing, CommuneFactory())
    demote(listing.shop.owner)
    api_client.force_authenticate(listing.shop.owner)

    refused(pay(api_client, order))

    order.refresh_from_db()
    assert order.status == PaymentOrder.Status.CREATED
    assert not http.calls


def test_a_payment_already_sent_goes_through(api_client, listing, http):
    order = order_for(listing, CommuneFactory())
    api_client.force_authenticate(listing.shop.owner)
    assert pay(api_client, order).status_code == 200
    demote(listing.shop.owner)

    again = pay(api_client, order)
    confirm(order)
    deliver_paid(order)

    assert (again.status_code, again.json()["status"]) == (200, "pending")
    assert boost_services.current_boost(listing.pk) is not None


def test_a_replayed_request_returns_the_existing_order(api_client, listing):
    body = boost_request(listing, CommuneFactory())
    order_for(listing, CommuneFactory())  # pose le tarif
    api_client.force_authenticate(listing.shop.owner)
    first = post_order(api_client, body, key="0b6f3c1e-8a52-4d0a-9c1b-2f7e5a4d9c11")
    demote(listing.shop.owner)

    again = post_order(api_client, body, key="0b6f3c1e-8a52-4d0a-9c1b-2f7e5a4d9c11")

    assert (again.status_code, again.json()["id"]) == (200, first.json()["id"])


def test_a_running_boost_continues(listing):
    order = order_for(listing, CommuneFactory())
    confirm(order)
    deliver_paid(order)

    demote(listing.shop.owner)

    assert boost_services.current_boost(listing.pk) is not None


def join_team(user) -> None:
    admin = cast(User, UserFactory(role=User.Role.ADMIN, is_staff=True, verified=True))
    team_services.set_team_role(admin, user.pk, User.Role.MODERATOR, reason="Arrivée")


def test_a_team_member_with_a_shop_neither_orders_nor_pays(api_client, listing, http):
    zone = CommuneFactory()
    order = order_for(listing, zone)
    join_team(listing.shop.owner)
    api_client.force_authenticate(listing.shop.owner)

    refused(post_order(api_client, boost_request(listing, zone)))
    refused(pay(api_client, order))

    assert PaymentOrder.objects.get().status == PaymentOrder.Status.CREATED
    assert not http.calls
