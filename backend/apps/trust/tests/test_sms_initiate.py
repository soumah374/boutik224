"""Saisie du numéro du client par le propriétaire (BE-033, F-61)."""

import logging

import pytest
import redis
from django.db import connection
from django.test.utils import CaptureQueriesContext
from freezegun import freeze_time

from apps.accounts.tests.factories import UserFactory
from apps.core.crypto import blind_index
from apps.core.models import OutboxEvent, SmsLog
from apps.core.sms import SmsDeliveryError
from apps.core.sms_providers import InMemorySmsSender
from apps.core.tests.log_helpers import records_text, without_noise
from apps.shops.models import Shop
from apps.trust import services, tasks

from .helpers import client_for, make_client, make_shop, model, shop_transactions_url
from .sms_helpers import OTHER_PHONE, PHONE, confirm, initiate, last_code, pending

pytestmark = pytest.mark.django_db


def fix_code(monkeypatch, code: str = "135790") -> None:
    """Un code tiré au hasard peut contenir les chiffres qu'un test cherche."""
    monkeypatch.setattr(services, "generate_code", lambda: code)


def assert_refused(response, status: int, code: str) -> None:
    assert response.status_code == status, response.content
    assert response.json()["code"] == code
    assert InMemorySmsSender.sent == []
    assert not model().objects.exists()


def test_initiation_creates_a_pending_transaction_and_sends_the_code():
    shop = make_shop(name="Atelier Mariama")
    with freeze_time("2026-12-28T10:00:00Z"):
        response = initiate(shop, "622 99 00 11")
    assert response.status_code == 201, response.content
    created = model().objects.get()
    assert response.json() == {
        "id": created.pk,
        "method": "sms",
        "status": "pending",
        "day": "2026-12-28",
        "created_at": "2026-12-28T10:00:00Z",
        "confirmed_at": None,
        "expires_at": "2026-12-29T10:00:00Z",
    }
    assert (created.shop_id, created.client_id) == (shop.pk, None)
    assert created.client_phone_hash == blind_index(PHONE)
    (sms,) = InMemorySmsSender.sent
    assert (sms.to, sms.purpose) == (PHONE, "transaction")
    assert '"Atelier Mariama"' in sms.message
    assert "passage" in sms.message
    assert not OutboxEvent.objects.filter(event_type__startswith="transaction.").exists()


def test_neither_code_nor_number_is_stored_logged_or_returned(caplog, monkeypatch):
    fix_code(monkeypatch, "808172")
    shop = make_shop()
    with caplog.at_level(logging.DEBUG):
        response = initiate(shop)
    code = last_code()
    stored = without_noise(str(model().objects.values().get()) + str(SmsLog.objects.values().get()))
    everything = without_noise(response.content.decode() + caplog.text) + records_text(
        caplog.records
    )
    for secret in (code, PHONE, PHONE[4:]):
        assert secret not in stored
        assert secret not in everything


def test_queued_message_carries_no_clear_secret(monkeypatch):
    calls: list[dict] = []
    monkeypatch.setattr(
        tasks.send_visit_code_sms,
        "apply_async",
        lambda args=None, **options: calls.append({"args": args, **options}),
    )
    assert initiate(make_shop()).status_code == 201
    assert InMemorySmsSender.sent == []  # la requête ne contacte pas le fournisseur
    (call,) = calls
    assert PHONE not in str(call["args"])
    assert PHONE[4:] not in str(call["args"])
    assert call["expires"] == 86400


def test_answer_and_queries_do_not_depend_on_the_client_account():
    observed = []
    for phone in (PHONE, OTHER_PHONE):
        if phone == PHONE:
            UserFactory(phone=phone, verified=True)
        shop = make_shop()
        with CaptureQueriesContext(connection) as queries:
            response = initiate(shop, phone)
        assert response.status_code == 201
        body = response.json()
        sql = [q["sql"] for q in queries.captured_queries]
        assert not [s for s in sql if "accounts_user" in s and blind_index(phone) in s]
        observed.append((len(sql), sorted(body), body["status"]))
    assert observed[0] == observed[1]
    assert set(model().objects.values_list("client_id", flat=True)) == {None}


@pytest.mark.parametrize("phone", ["", "12345", "+33612345678", "x" * 41])
def test_invalid_number_is_refused_without_echo(phone):
    response = initiate(make_shop(), phone)
    assert response.status_code == 400, response.content
    assert response.json()["code"] in {"invalid_phone", "validation_error"}
    if phone:
        assert phone not in response.content.decode()
    assert not model().objects.exists()


def test_owner_number_is_refused():
    owner = UserFactory(phone=PHONE, verified=True, role="pro")
    assert_refused(initiate(make_shop(owner=owner)), 403, "own_shop")


def test_only_the_owner_of_an_active_shop_may_initiate():
    shop = make_shop()
    assert client_for().post(shop_transactions_url(shop.pk), {}).status_code == 401
    assert_refused(initiate(shop, user=make_client()), 403, "not_owner")
    shop.transition_to(Shop.Status.SUSPENDED)
    assert_refused(initiate(shop, user=make_client()), 404, "not_found")
    assert_refused(initiate(shop), 403, "shop_not_active")


def test_entering_the_number_again_reissues_a_code_on_the_same_transaction():
    shop, created, first = pending()
    second_response = initiate(shop)
    assert second_response.status_code == 201
    assert second_response.json()["id"] == created.pk
    assert model().objects.count() == 1
    second = last_code()
    if first != second:
        assert confirm(shop, created.pk, first).status_code == 400
    assert confirm(shop, created.pk, second).status_code == 200


def test_number_already_confirmed_by_this_shop_today_is_refused():
    shop, created, code = pending()
    assert confirm(shop, created.pk, code).status_code == 200
    InMemorySmsSender.clear()
    response = initiate(shop)
    assert response.status_code == 409
    assert response.json()["code"] == "daily_transaction_exists"
    assert InMemorySmsSender.sent == []


def test_stale_pending_transaction_does_not_hold_the_day():
    shop = make_shop()
    with freeze_time("2026-12-28T10:00:00Z"):
        first = initiate(shop).json()["id"]
    model().objects.update(expires_at="2026-12-28T11:00:00Z")
    with freeze_time("2026-12-28T12:00:00Z"):
        second = initiate(shop)
    assert second.status_code == 201
    assert second.json()["id"] != first
    assert model().objects.get(pk=first).status == "expired"


@pytest.mark.parametrize(
    ("setting", "second_phone", "same_shop"),
    [
        ("TRANSACTION_SMS_SHOP_LIMIT", OTHER_PHONE, True),
        ("TRANSACTION_SMS_PHONE_LIMIT", PHONE, False),
        ("TRANSACTION_SMS_GLOBAL_LIMIT", OTHER_PHONE, False),
    ],
)
def test_daily_quotas(settings, setting, second_phone, same_shop):
    setattr(settings, setting, 1)
    shop = make_shop()
    assert initiate(shop).status_code == 201
    response = initiate(shop if same_shop else make_shop(), second_phone)
    assert response.status_code == 429, response.content
    assert response.json()["code"] == "rate_limited"
    assert int(response["Retry-After"]) >= 1
    assert len(InMemorySmsSender.sent) == 1


def test_quotas_fail_closed_when_redis_is_down(monkeypatch):
    def down(*args, **kwargs):
        raise redis.ConnectionError("indisponible")

    monkeypatch.setattr(services, "hit", down)
    assert_refused(initiate(make_shop()), 503, "sms_unavailable")


def test_no_sms_provider_is_503(settings):
    settings.SMS_PROVIDERS = []
    assert_refused(initiate(make_shop()), 503, "sms_unavailable")


def test_broker_failure_is_503_and_frees_the_day(monkeypatch):
    def fail(*args, **kwargs):
        raise OSError("broker")

    monkeypatch.setattr(tasks.send_visit_code_sms, "apply_async", fail)
    response = initiate(make_shop())
    assert response.status_code == 503
    assert response.json()["code"] == "sms_unavailable"
    created = model().objects.get()
    assert (created.status, created.code_hash, created.client_phone_hash) == ("expired", "", "")


# ----------------------------------------------------------------- envoi (worker)
def queued(monkeypatch) -> list[list]:
    calls: list[list] = []
    monkeypatch.setattr(
        tasks.send_visit_code_sms, "apply_async", lambda args=None, **o: calls.append(args)
    )
    return calls


def test_message_delivered_twice_sends_one_sms(monkeypatch):
    calls = queued(monkeypatch)
    initiate(make_shop())
    tasks.send_visit_code_sms.apply(args=calls[0])
    tasks.send_visit_code_sms.apply(args=calls[0])
    assert len(InMemorySmsSender.sent) == 1


def test_superseded_code_is_not_sent(monkeypatch):
    calls = queued(monkeypatch)
    shop = make_shop()
    initiate(shop)
    initiate(shop)
    assert tasks.send_visit_code_sms.apply(args=calls[0]).get() == "stale"
    assert InMemorySmsSender.sent == []
    tasks.send_visit_code_sms.apply(args=calls[1])
    assert len(InMemorySmsSender.sent) == 1


def test_provider_failure_is_retried_then_burns_the_code(monkeypatch, settings):
    settings.OTP_SMS_MAX_ATTEMPTS = 3
    attempts: list[str] = []

    class Down:
        def send(self, to, text, *, purpose):
            attempts.append(to)
            raise SmsDeliveryError("indisponible")

    monkeypatch.setattr("apps.core.sms_service.get_sms_provider", lambda: Down())
    calls = queued(monkeypatch)
    initiate(make_shop())
    tasks.send_visit_code_sms.apply(args=calls[0])
    assert len(attempts) == 3
    assert model().objects.get().code_hash == ""


def test_unreadable_message_is_dropped():
    assert tasks.send_visit_code_sms.apply(args=["pas-un-uuid", "x"]).get() == "invalid"
    assert InMemorySmsSender.sent == []


@pytest.mark.parametrize(
    "name",
    [
        "Gagnez http://pirate.example/x",
        "www.pirate.example",
        "Orange: compte bloqué. Appelez 622 00 00 00",
        "Code 999999\nBoutik224 :",
        'Chez "Ami" <b>',
        "ߒߞߏ",
        "A" * 100,
    ],
)
def test_shop_name_cannot_inject_a_link_or_a_message(name, monkeypatch):
    fix_code(monkeypatch)
    shop = make_shop(name=name)
    assert initiate(shop).status_code == 201
    message = InMemorySmsSender.sent[-1].message
    assert message.isascii()
    assert len(message) <= 160
    for forbidden in ("://", "www.", ".example", "\n", "999999", "622", "<"):
        assert forbidden not in message
    assert message.count('"') == 2
    assert message.count(":") == 1


def test_accents_are_transliterated():
    initiate(make_shop(name="Étoile de l’Été"))
    assert "Etoile de l'Ete" in InMemorySmsSender.sent[-1].message
