"""POST /api/v1/payments/orders/ : montant du serveur, idempotence, droits, quota."""

import uuid
from datetime import timedelta

import pytest
import redis
from django.utils import timezone
from freezegun import freeze_time

from apps.accounts.services import anonymize_account
from apps.accounts.tests.factories import ProUserFactory
from apps.listings import listing_services
from apps.payments import services
from apps.payments.errors import OrderAccountDeletedError
from apps.payments.models import PaymentOrder, Tariff
from apps.referentials.tests.factories import CommuneFactory

from .factories import TariffFactory
from .helpers import ORDERS_URL, boost_request, post_order, priced_listing_and_client

pytestmark = pytest.mark.django_db


@pytest.fixture
def listing(api_client):
    return priced_listing_and_client(api_client, amount=1_500)


def test_creates_an_order_with_the_server_tariff(api_client):
    commune = CommuneFactory()

    # Tarif et annonce créés à l'heure figée : à l'heure réelle, le tarif finirait par prendre
    # effet après la commande.
    with freeze_time("2026-12-28 10:00:00"):
        listing = priced_listing_and_client(api_client, amount=1_500)
        response = post_order(api_client, boost_request(listing, commune))

    assert response.status_code == 201
    order = PaymentOrder.objects.get()
    assert response.json() == {
        "id": order.pk,
        "product": "listing_boost",
        "listing_id": listing.pk,
        "duration_days": 7,
        "commune": {"code": commune.code, "name": commune.name},
        "amount": 1_500,
        "currency": "GNF",
        "operator": "orange_money",
        "status": "created",
        "created_at": "2026-12-28T10:00:00Z",
        "expires_at": "2026-12-28T10:15:00Z",
        "paid_at": None,
        "boost_state": None,
        "activate_before": None,
    }
    assert order.buyer == listing.shop.owner


def test_uses_the_commune_tariff(api_client, listing):
    commune = CommuneFactory()
    TariffFactory(commune=commune, amount=4_000)

    response = post_order(api_client, boost_request(listing, commune))

    assert response.json()["amount"] == 4_000


def test_a_tariff_change_does_not_touch_existing_orders(api_client, listing):
    first = post_order(api_client, boost_request(listing)).json()
    TariffFactory(amount=9_000, effective_from=timezone.now() - timedelta(seconds=1))

    second = post_order(api_client, boost_request(listing)).json()

    assert (PaymentOrder.objects.get(pk=first["id"]).amount, second["amount"]) == (1_500, 9_000)


def test_without_a_tariff_the_order_is_refused(api_client, listing):
    Tariff.objects.all().delete()

    response = post_order(api_client, boost_request(listing))

    assert response.status_code == 409
    assert response.json()["code"] == "price_unavailable"
    assert not PaymentOrder.objects.exists()


@pytest.mark.parametrize("field", ["amount", "price", "currency"])
def test_an_amount_sent_by_the_client_is_refused(api_client, listing, field):
    response = post_order(api_client, boost_request(listing, **{field: 1}))

    assert response.status_code == 400
    assert response.json()["code"] == "validation_error"
    assert field in response.json()["details"]
    assert not PaymentOrder.objects.exists()


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"product": "subscription"}, "product"),
        ({"product": "sms_credits"}, "product"),
        ({"operator": "cash"}, "operator"),
        ({"duration_days": 0}, "duration_days"),
        ({"commune": "inconnue"}, "commune"),
    ],
)
def test_invalid_input_is_refused(api_client, listing, changes, field):
    response = post_order(api_client, boost_request(listing, **changes))

    assert response.status_code == 400
    assert field in response.json()["details"]


@pytest.mark.parametrize("headers", [{}, {"HTTP_IDEMPOTENCY_KEY": "622000000"}])
def test_a_uuid_idempotency_key_is_mandatory(api_client, listing, headers):
    response = api_client.post(ORDERS_URL, boost_request(listing), format="json", **headers)

    assert response.status_code == 400
    assert "Idempotency-Key" in response.json()["details"]
    assert not PaymentOrder.objects.exists()


def test_the_same_key_and_request_return_the_same_order(api_client, listing):
    key, body = uuid.uuid4(), boost_request(listing)
    first = post_order(api_client, body, key)
    Tariff.objects.all().delete()  # le rejeu ne dépend plus des conditions de la création
    listing_services.mark_sold(listing.shop.owner, listing.pk)

    replay = post_order(api_client, body, key)

    assert replay.status_code == 200
    assert replay.json() == first.json()
    assert PaymentOrder.objects.count() == 1


@pytest.mark.parametrize(
    "changes", [{"operator": "mtn_momo"}, {"duration_days": 30}, {"listing_id": 999_999}]
)
def test_the_same_key_with_another_request_conflicts(api_client, listing, changes):
    key, body = uuid.uuid4(), boost_request(listing)
    post_order(api_client, body, key)

    response = post_order(api_client, {**body, **changes}, key)

    assert response.status_code == 409
    assert response.json()["code"] == "idempotency_conflict"
    assert PaymentOrder.objects.count() == 1


def test_the_same_key_for_another_account_is_independent(api_client, listing):
    key = uuid.uuid4()
    post_order(api_client, boost_request(listing), key)
    other = priced_listing_and_client(api_client)

    response = post_order(api_client, boost_request(other), key)

    assert response.status_code == 201


def test_another_accounts_listing_is_not_found(api_client, listing):
    api_client.force_authenticate(ProUserFactory(verified=True))

    response = post_order(api_client, boost_request(listing))

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_a_suspended_listing_cannot_be_boosted(api_client, listing):
    listing_services.suspend_listing(listing.pk)

    response = post_order(api_client, boost_request(listing))

    assert response.status_code == 409
    assert response.json()["code"] == "listing_not_boostable"


def test_a_listing_in_a_hidden_shop_cannot_be_boosted(api_client, listing):
    type(listing.shop).objects.filter(pk=listing.shop_id).update(status="suspended")

    response = post_order(api_client, boost_request(listing))

    assert response.json()["code"] == "listing_not_boostable"


def test_authentication_is_required(api_client, listing):
    api_client.force_authenticate(None)

    assert post_order(api_client, boost_request(listing)).status_code == 401


def test_creation_quota_per_account_spares_replays(api_client, listing, settings):
    settings.PAYMENT_ORDER_LIMIT = 1
    key, body = uuid.uuid4(), boost_request(listing)
    post_order(api_client, body, key)

    assert post_order(api_client, body, key).status_code == 200
    refused = post_order(api_client, boost_request(listing))

    assert refused.status_code == 429
    assert refused.json()["code"] == "rate_limited"
    assert PaymentOrder.objects.count() == 1


def test_a_deleted_account_cannot_create_an_order(listing):
    owner = listing.shop.owner
    stale = type(owner).objects.get(pk=owner.pk)
    anonymize_account(owner)

    with pytest.raises(OrderAccountDeletedError):
        services.create_order(
            stale,
            idempotency_key=uuid.uuid4(),
            product="listing_boost",
            listing_id=listing.pk,
            duration_days=7,
            commune=CommuneFactory().code,
            operator="orange_money",
        )


def test_replaying_a_stale_order_returns_it_expired(api_client, listing):
    key, body = uuid.uuid4(), boost_request(listing)
    created = post_order(api_client, body, key).json()

    with freeze_time(PaymentOrder.objects.get().expires_at):
        replay = post_order(api_client, body, key)

    assert (replay.status_code, replay.json()["id"]) == (200, created["id"])
    assert replay.json()["status"] == "expired"


def test_an_unavailable_redis_does_not_block_creation(api_client, listing, monkeypatch, caplog):
    def down(*args, **kwargs):
        raise redis.RedisError()

    monkeypatch.setattr(services, "hit", down)

    assert post_order(api_client, boost_request(listing)).status_code == 201
    assert "payment_order_quota_unavailable" in caplog.text
