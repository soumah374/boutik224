"""Lecture : liste, détail, reçu, isolement entre comptes, suppression de compte."""

from datetime import timedelta

import pytest
from freezegun import freeze_time

from apps.accounts.services import anonymize_account
from apps.accounts.tests.factories import ProUserFactory
from apps.payments import services
from apps.payments.models import PaymentOrder
from apps.referentials.tests.factories import CommuneFactory

from .factories import PaymentOrderFactory
from .helpers import ORDERS_URL

pytestmark = pytest.mark.django_db


@pytest.fixture
def buyer(api_client):
    user = ProUserFactory(verified=True)
    api_client.force_authenticate(user)
    return user


def _detail(order):
    return f"{ORDERS_URL}{order.pk}/"


def _receipt(order):
    return f"{ORDERS_URL}{order.pk}/receipt/"


def _paid(order):
    return services.mark_paid(order.pk, amount=order.amount, provider_reference=f"TX{order.pk}")


def test_list_shows_only_my_orders_newest_first_with_a_cursor(api_client, buyer):
    mine = PaymentOrderFactory.create_batch(3, buyer=buyer)
    PaymentOrderFactory()

    first = api_client.get(ORDERS_URL, {"limit": 2}).json()
    second = api_client.get(first["next"]).json()

    assert [o["id"] for o in first["results"] + second["results"]] == [
        o.pk for o in reversed(mine)
    ]
    assert "count" not in first


@pytest.mark.parametrize("size", [1, 10])
def test_list_has_a_constant_query_count(api_client, buyer, size, django_assert_num_queries):
    PaymentOrderFactory.create_batch(size, buyer=buyer, commune=CommuneFactory())

    # Recherche des commandes périmées (transaction : 2 requêtes de point de reprise) puis page.
    with django_assert_num_queries(4):
        response = api_client.get(ORDERS_URL)

    assert len(response.json()["results"]) == size


@pytest.mark.parametrize("path", [ORDERS_URL, "{pk}/"])
def test_reading_expires_a_stale_order_without_waiting_for_beat(api_client, buyer, path):
    order = PaymentOrderFactory(buyer=buyer)
    url = path if path == ORDERS_URL else f"{ORDERS_URL}{order.pk}/"

    with freeze_time(order.expires_at + timedelta(seconds=1)):
        body = api_client.get(url).json()

    assert (body["results"][0] if "results" in body else body)["status"] == "expired"
    order.refresh_from_db()
    assert order.status == "expired"


def test_detail(api_client, buyer):
    order = PaymentOrderFactory(buyer=buyer)

    body = api_client.get(_detail(order)).json()

    assert (body["id"], body["amount"], body["status"]) == (order.pk, order.amount, "created")


@pytest.mark.parametrize("url", [_detail, _receipt])
def test_another_accounts_order_is_not_found_and_untouched(api_client, buyer, url):
    order = PaymentOrderFactory()

    with freeze_time(order.expires_at + timedelta(seconds=1)):
        response = api_client.get(url(order))

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"
    order.refresh_from_db()
    assert order.status == "created"


@pytest.mark.parametrize("url", [lambda o: ORDERS_URL, _detail, _receipt])
def test_reading_requires_authentication(api_client, url):
    assert api_client.get(url(PaymentOrderFactory())).status_code == 401


def test_receipt_of_a_paid_order(api_client, buyer):
    with freeze_time("2026-12-28 10:00:00"):
        order = PaymentOrderFactory(buyer=buyer, target_id=42, amount=1_500)
        _paid(order)
    order.refresh_from_db()

    response = api_client.get(_receipt(order))

    assert response.status_code == 200
    assert response.json() == {
        "receipt_number": order.receipt_number,
        "order_id": order.pk,
        "product": "listing_boost",
        "listing_id": 42,
        "duration_days": 7,
        "amount": 1_500,
        "currency": "GNF",
        "operator": "orange_money",
        "provider_reference": f"TX{order.pk}",
        "status": "paid",
        "paid_at": "2026-12-28T10:00:00Z",
    }


@pytest.mark.parametrize("state", ["created", "failed", "expired"])
def test_an_unpaid_order_has_no_receipt(api_client, buyer, state):
    order = PaymentOrderFactory(buyer=buyer)
    PaymentOrder.objects.filter(pk=order.pk).update(status=state)

    response = api_client.get(_receipt(order))

    assert response.status_code == 409
    assert response.json()["code"] == "receipt_unavailable"


def test_a_refunded_order_keeps_its_receipt(api_client, buyer):
    order = PaymentOrderFactory(buyer=buyer)
    _paid(order).transition_to("refunded")

    assert api_client.get(_receipt(order)).json()["status"] == "refunded"


def test_account_deletion_keeps_the_accounting_records_without_personal_data():
    user = ProUserFactory(verified=True)
    order = PaymentOrderFactory(buyer=user)
    _paid(order)

    anonymize_account(user)

    order.refresh_from_db()
    assert (order.status, order.buyer_id, order.amount) == ("paid", user.pk, 1_000)
    assert order.buyer.phone is None
    assert not order.buyer.full_name
