"""Saisie du code dicté par le client (BE-033, F-61)."""

import logging

import pytest
from freezegun import freeze_time

from apps.accounts import otp
from apps.accounts.tests.factories import UserFactory
from apps.accounts.tests.otp_helpers import issue_code, verify_otp
from apps.core.crypto import blind_index
from apps.core.models import OutboxEvent
from apps.shops.models import Shop
from apps.trust import services

from .helpers import client_for, make_client, make_shop, model, scan, token_of
from .sms_helpers import PHONE, confirm, confirm_url, initiate, last_code, pending, wrong

pytestmark = pytest.mark.django_db


def events():
    return list(OutboxEvent.objects.filter(event_type__startswith="transaction."))


def test_right_code_confirms_and_publishes():
    shop, created, code = pending()
    response = confirm(shop, created.pk, code)
    assert response.status_code == 200, response.content
    assert response.json()["status"] == "confirmed"
    assert response.json()["method"] == "sms"
    assert set(response.json()) == {"id", "method", "status", "day", "created_at", "confirmed_at"}
    subject = model().objects.get()
    assert (subject.status, subject.code_hash, subject.expires_at) == ("confirmed", "", None)
    (event,) = events()
    assert event.event_type == "transaction.confirmed"
    assert event.payload == {
        "version": 1,
        "transaction_id": subject.pk,
        "shop_id": shop.pk,
        "client_id": None,
    }


def test_existing_account_is_linked_at_confirmation():
    client = UserFactory(phone=PHONE, verified=True)
    shop, created, code = pending()
    assert confirm(shop, created.pk, code).status_code == 200
    assert model().objects.get().client_id == client.pk
    assert events()[0].payload["client_id"] == client.pk


def test_confirmation_is_rolled_back_when_the_event_cannot_be_written(monkeypatch):
    shop, created, code = pending()

    def fail(*args, **kwargs):
        raise RuntimeError("outbox indisponible")

    monkeypatch.setattr(services, "publish_event", fail)
    with pytest.raises(RuntimeError):
        services.confirm_by_code(shop.owner, shop.pk, created.pk, code)
    assert model().objects.get().status == "pending"


def test_code_is_single_use():
    shop, created, code = pending()
    assert confirm(shop, created.pk, code).status_code == 200
    again = confirm(shop, created.pk, code)
    assert again.status_code == 409
    assert again.json()["code"] == "invalid_transition"
    assert len(events()) == 1


def test_three_wrong_codes_burn_the_code(caplog):
    shop, created, code = pending()
    with caplog.at_level(logging.DEBUG):
        for left in (2, 1, 0):
            response = confirm(shop, created.pk, wrong(code))
            assert response.status_code == 400, response.content
            assert response.json()["code"] == "invalid_code"
            assert response.json()["details"] == {"attempts_left": left}
        assert confirm(shop, created.pk, code).json()["code"] == "invalid_code"
    assert model().objects.get().status == "pending"
    assert code not in caplog.text
    initiate(shop)  # un nouveau code repart avec trois essais
    assert confirm(shop, created.pk, last_code()).status_code == 200


@pytest.mark.parametrize("body", [{}, {"code": "12345"}, {"code": "abcdef"}, {"code": "1" * 50}])
def test_malformed_code_is_a_validation_error_and_costs_nothing(body):
    shop, created, _ = pending()
    response = client_for(shop.owner).post(confirm_url(shop.pk, created.pk), body, format="json")
    assert response.status_code == 400
    assert response.json()["code"] == "validation_error"
    assert model().objects.get().code_attempts == 0


def test_only_the_owner_of_the_shop_of_the_transaction_may_confirm():
    shop, created, code = pending()
    other = make_shop()
    assert client_for().post(confirm_url(shop.pk, created.pk), {"code": code}).status_code == 401
    assert confirm(shop, created.pk, code, user=make_client()).json()["code"] == "not_owner"
    assert confirm(other, created.pk, code).status_code == 404
    assert confirm(shop, 999_999, code).status_code == 404
    shop.transition_to(Shop.Status.SUSPENDED)
    assert confirm(shop, created.pk, code).json()["code"] == "shop_not_active"
    assert model().objects.get().status == "pending"


def test_qr_transaction_has_no_code_to_confirm():
    shop, client = make_shop(), make_client()
    created = scan(client, token_of(shop)).json()["id"]
    assert confirm(shop, created, "000000").json()["code"] == "invalid_transition"


@pytest.mark.parametrize(
    ("at", "status", "code"),
    [("2026-12-29T09:59:59Z", 200, None), ("2026-12-29T10:00:00Z", 409, "transaction_expired")],
)
def test_code_lasts_as_long_as_the_transaction(at, status, code):
    with freeze_time("2026-12-28T10:00:00Z"):
        shop, created, sms_code = pending()
    with freeze_time(at):
        response = confirm(shop, created.pk, sms_code)
    assert response.status_code == status, response.content
    subject = model().objects.get()
    if code:
        assert response.json()["code"] == code
        assert (subject.status, subject.client_phone_hash) == ("expired", "")
        assert events() == []
        with freeze_time(at):
            assert confirm(shop, created.pk, sms_code).json()["code"] == "transaction_expired"


def test_visit_code_never_logs_in(api_client):
    UserFactory(phone=PHONE, verified=True)
    _, _, code = pending()
    assert verify_otp(api_client, code, phone=PHONE).status_code == 401
    # Même en recopiant son hash à la place d'un code de connexion, il ne vaut rien.
    assert model().objects.get().code_hash != otp.code_hash(blind_index(PHONE), code)


def test_login_code_never_confirms_a_visit(api_client, sms_outbox):
    shop, created, visit_code = pending()
    login_code = issue_code(api_client, sms_outbox, phone=PHONE)
    if login_code != visit_code:
        assert confirm(shop, created.pk, login_code).json()["code"] == "invalid_code"
    model().objects.update(code_hash=otp.code_hash(blind_index(PHONE), login_code))
    assert confirm(shop, created.pk, login_code).json()["code"] == "invalid_code"


def test_code_of_one_transaction_does_not_confirm_another():
    shop, created, code = pending()
    other_shop, other, _ = pending()
    model().objects.filter(pk=other.pk).update(
        code_hash=model().objects.get(pk=created.pk).code_hash
    )
    assert confirm(other_shop, other.pk, code).json()["code"] == "invalid_code"


def test_scan_replaces_the_pending_sms_of_the_day():
    client = UserFactory(phone=PHONE, verified=True)
    shop, created, code = pending()
    response = scan(client, token_of(shop))
    assert response.status_code == 201, response.content
    assert model().objects.get(pk=created.pk).status == "expired"
    assert confirm(shop, created.pk, code).json()["code"] == "transaction_expired"


def test_sms_after_a_scan_answers_as_usual_but_cannot_be_confirmed():
    client = UserFactory(phone=PHONE, verified=True)
    shop = make_shop()
    assert scan(client, token_of(shop)).status_code == 201
    shop, created, code = pending(shop)
    response = confirm(shop, created.pk, code)
    assert response.status_code == 409
    assert response.json()["code"] == "daily_transaction_exists"
    assert model().objects.get(pk=created.pk).status == "expired"
    assert len(events()) == 1
