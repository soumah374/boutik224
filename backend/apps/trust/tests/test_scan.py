"""Confirmation d'une prestation par scan du QR (BE-032, F-50, F-61)."""

import logging
from datetime import date

import pytest
import redis
import responses
from django.utils import timezone
from freezegun import freeze_time

from apps.accounts import services as account_services
from apps.core.models import OutboxEvent
from apps.shops import services as shop_services
from apps.shops.models import Shop

from .helpers import (
    URL,
    client_for,
    make_client,
    make_shop,
    model,
    qr_url_of,
    scan,
    token_of,
)

pytestmark = pytest.mark.django_db


def events() -> list[OutboxEvent]:
    return list(OutboxEvent.objects.filter(event_type__startswith="transaction."))


def assert_refused(response, status: int, code: str) -> None:
    assert response.status_code == status, response.content
    assert response.json()["code"] == code
    assert not model().objects.exists()
    assert events() == []


@pytest.mark.parametrize("form", ["token", "url", "url_without_slash", "other_host"])
def test_valid_scan_creates_a_confirmed_transaction(form):
    shop, client = make_shop(), make_client()
    token = token_of(shop)
    value = {
        "token": token,
        "url": qr_url_of(shop),
        "url_without_slash": qr_url_of(shop).rstrip("/"),
        "other_host": f"http://pirate.example/q/{token}/?utm=1",
    }[form]
    with freeze_time("2026-12-28T10:00:00Z"), responses.RequestsMock() as http:
        response = scan(client, value)
        assert len(http.calls) == 0  # l'URL scannée n'est jamais suivie
    assert response.status_code == 201, response.content
    created = model().objects.get()
    assert (created.shop_id, created.client_id) == (shop.pk, client.pk)
    assert (created.status, created.method) == ("confirmed", "qr")
    assert created.day == date(2026, 12, 28)
    assert created.confirmed_at is not None
    assert response.json() == {
        "id": created.pk,
        "shop": {"id": shop.pk, "name": shop.name},
        "method": "qr",
        "status": "confirmed",
        "day": "2026-12-28",
        "created_at": "2026-12-28T10:00:00Z",
        "confirmed_at": "2026-12-28T10:00:00Z",
        "dispute_status": None,
        "reviewable": True,
    }


def test_confirmation_publishes_an_event_with_identifiers_only():
    shop, client = make_shop(), make_client()
    assert scan(client, token_of(shop)).status_code == 201
    (event,) = events()
    assert event.event_type == "transaction.confirmed"
    assert event.payload == {
        "version": 1,
        "transaction_id": model().objects.get().pk,
        "shop_id": shop.pk,
        "client_id": client.pk,
    }


def test_transaction_is_rolled_back_when_the_event_cannot_be_written(monkeypatch):
    from apps.trust import services

    def fail(*args, **kwargs):
        raise RuntimeError("outbox indisponible")

    monkeypatch.setattr(services, "publish_event", fail)
    with pytest.raises(RuntimeError):
        services.confirm_by_qr(make_client(), token_of(make_shop()))
    assert not model().objects.exists()


def bad_tokens(shop) -> dict[str, str]:
    token = token_of(shop)
    flipped = token[:-1] + ("A" if token[-1] != "A" else "B")
    return {
        "forged": flipped,
        "unknown_path": f"https://boutik224.test/s/{token}/",
        "extra_segment": f"https://boutik224.test/q/{token}/more",
        "broken_url": f"http://[/q/{token}/",
        "garbage": "bonjour",
    }


@pytest.mark.parametrize(
    "case", ["forged", "unknown_path", "extra_segment", "broken_url", "garbage"]
)
def test_invalid_token_is_refused_without_echoing_it(case, caplog):
    shop = make_shop()
    value = bad_tokens(shop)[case]
    with caplog.at_level(logging.DEBUG):
        response = scan(make_client(), value)
    assert_refused(response, 400, "invalid_qr_token")
    assert value not in response.content.decode()
    assert value not in caplog.text
    assert token_of(shop)[:-1] not in response.content.decode() + caplog.text


def test_successful_scan_never_logs_the_token(caplog):
    shop = make_shop()
    token = token_of(shop)
    with caplog.at_level(logging.DEBUG):
        assert scan(make_client(), token).status_code == 201
    assert token not in caplog.text
    assert token not in str([r.__dict__ for r in caplog.records])


def test_revoked_token_is_refused():
    shop = make_shop()
    old = token_of(shop)
    shop_services.rotate_qr(shop.owner, shop)
    assert_refused(scan(make_client(), old), 400, "invalid_qr_token")


@pytest.mark.parametrize("status", [Shop.Status.SUSPENDED, Shop.Status.CLOSED])
def test_inactive_shop_is_refused(status):
    shop = make_shop()
    token = token_of(shop)
    shop.transition_to(status)
    assert_refused(scan(make_client(), token), 400, "invalid_qr_token")


@pytest.mark.parametrize("payload", [{}, {"qr_token": ""}, {"qr_token": "x" * 501}])
def test_missing_or_oversized_field_is_a_validation_error(payload):
    response = client_for(make_client()).post(URL, payload, format="json")
    assert_refused(response, 400, "validation_error")
    assert "x" * 501 not in response.content.decode()


def test_owner_cannot_confirm_their_own_shop():
    shop = make_shop()
    assert_refused(scan(shop.owner, token_of(shop)), 403, "own_shop")


def test_anonymous_is_refused():
    assert_refused(scan(None, token_of(make_shop())), 401, "not_authenticated")


def test_inactive_account_is_refused():
    client = make_client()
    client.is_active = False
    client.save(update_fields=["is_active"])
    assert_refused(scan(client, token_of(make_shop())), 403, "account_unavailable")


def test_account_anonymized_after_authentication_is_refused():
    shop, client = make_shop(), make_client()
    stale = type(client).objects.get(pk=client.pk)  # requête authentifiée avant la suppression
    account_services.anonymize_account(client)
    assert_refused(scan(stale, token_of(shop)), 403, "account_unavailable")


def test_second_scan_of_the_day_is_refused():
    shop, client = make_shop(), make_client()
    token = token_of(shop)
    with freeze_time("2026-12-28T00:00:00Z"):
        assert scan(client, token).status_code == 201
    with freeze_time("2026-12-28T23:59:59Z"):
        response = scan(client, token)
    assert response.status_code == 409, response.content
    assert response.json()["code"] == "daily_transaction_exists"
    assert model().objects.count() == 1
    assert len(events()) == 1


def test_next_day_another_shop_and_another_client_are_accepted():
    shop, other_shop, client = make_shop(), make_shop(), make_client()
    with freeze_time("2026-12-28T23:59:59Z"):
        assert scan(client, token_of(shop)).status_code == 201
        assert scan(client, token_of(other_shop)).status_code == 201
        assert scan(make_client(), token_of(shop)).status_code == 201
    with freeze_time("2026-12-29T00:00:00Z"):
        assert scan(client, token_of(shop)).status_code == 201
    assert model().objects.count() == 4


def test_cancelled_transaction_does_not_free_the_day():
    shop, client = make_shop(), make_client()
    assert scan(client, token_of(shop)).status_code == 201
    model().objects.get().transition_to("cancelled")
    response = scan(client, token_of(shop))
    assert response.status_code == 409
    assert response.json()["code"] == "daily_transaction_exists"


def test_day_is_the_conakry_day():
    with freeze_time("2026-12-28T23:30:00Z"):
        assert scan(make_client(), token_of(make_shop())).status_code == 201
        assert model().objects.get().day == timezone.now().date()


def test_creation_quota_is_per_account(settings):
    settings.TRANSACTION_CREATE_LIMIT = 2
    shop, client = make_shop(), make_client()
    assert scan(client, "bonjour").status_code == 400  # les refus comptent
    assert scan(client, token_of(shop)).status_code == 201
    response = scan(client, token_of(shop))
    assert response.status_code == 429, response.content
    assert response.json()["code"] == "rate_limited"
    assert int(response["Retry-After"]) >= 1
    assert scan(make_client(), token_of(shop)).status_code == 201


def test_quota_is_open_when_redis_is_down(monkeypatch):
    from apps.trust import services

    def down(*args, **kwargs):
        raise redis.ConnectionError

    monkeypatch.setattr(services, "hit", down)
    assert scan(make_client(), token_of(make_shop())).status_code == 201
