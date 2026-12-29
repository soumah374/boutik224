"""Expiration, rattachement au compte et suppression de compte (BE-033)."""

from datetime import timedelta

import pytest
from django.utils import timezone
from freezegun import freeze_time

from apps.accounts import services as account_services
from apps.accounts.tests.factories import UserFactory
from apps.accounts.tests.otp_helpers import issue_code, verify_otp
from apps.core.crypto import blind_index
from apps.core.models import OutboxEvent
from apps.trust import events, services, tasks

from .helpers import URL, client_for, make_client, make_shop, model, scan, token_of
from .sms_helpers import OTHER_PHONE, PHONE, confirmed_by_sms, initiate, pending

pytestmark = pytest.mark.django_db


def test_periodic_task_expires_stale_pending_transactions_in_batches(settings):
    settings.TRANSACTION_EXPIRY_BATCH_SIZE = 1
    with freeze_time("2026-12-28T10:00:00Z"):
        _, first, _ = pending()
        _, second, _ = pending()
    with freeze_time("2026-12-28T11:00:00Z"):
        _, recent, _ = pending()
    with freeze_time("2026-12-29T10:00:00Z"):
        assert tasks.expire_transactions.apply().get() == 2
        assert tasks.expire_transactions.apply().get() == 0  # rejouable
    states = dict(model().objects.values_list("pk", "status"))
    assert states == {first.pk: "expired", second.pk: "expired", recent.pk: "pending"}
    assert set(
        model().objects.filter(status="expired").values_list("client_phone_hash", "code_hash")
    ) == {("", "")}


def test_periodic_task_is_scheduled(settings):
    entry = settings.CELERY_BEAT_SCHEDULE["trust-expire-transactions"]
    assert entry["task"] == tasks.expire_transactions.name


def test_hash_of_a_linked_client_is_dropped_the_next_day():
    UserFactory(phone=PHONE, verified=True)
    with freeze_time("2026-12-28T10:00:00Z"):
        confirmed_by_sms()
        services.expire_transactions()
        assert model().objects.get().client_phone_hash == blind_index(PHONE)
    with freeze_time("2026-12-29T00:00:00Z"):
        services.expire_transactions()
    assert model().objects.get().client_phone_hash == ""


def test_hash_of_a_client_without_account_is_kept_for_a_limited_time(settings):
    settings.TRANSACTION_PHONE_HASH_RETENTION_DAYS = 30
    with freeze_time("2026-12-28T10:00:00Z"):
        confirmed_by_sms()
    with freeze_time("2027-01-27T09:59:00Z"):
        services.expire_transactions()
        assert model().objects.get().client_phone_hash == blind_index(PHONE)
    with freeze_time("2027-01-27T10:00:00Z"):
        services.expire_transactions()
    subject = model().objects.get()
    assert (subject.client_phone_hash, subject.status) == ("", "confirmed")


def test_login_attaches_the_past_visits(api_client, sms_outbox):
    shop, subject = confirmed_by_sms()
    _, waiting, _ = pending(make_shop())
    _, other = confirmed_by_sms(phone=OTHER_PHONE)
    code = issue_code(api_client, sms_outbox, phone=PHONE)
    response = verify_otp(api_client, code, phone=PHONE)
    assert response.status_code == 200, response.content
    subject.refresh_from_db()
    assert subject.client_id is not None
    assert model().objects.get(pk=waiting.pk).client_id is None
    assert model().objects.get(pk=other.pk).client_id is None
    linked = OutboxEvent.objects.get(event_type="transaction.client_linked")
    assert linked.payload == {
        "version": 1,
        "transaction_id": subject.pk,
        "shop_id": shop.pk,
        "client_id": subject.client_id,
    }
    services.attach_client(subject.client)  # rejouable
    assert OutboxEvent.objects.filter(event_type="transaction.client_linked").count() == 1


def test_attached_visit_is_listed_and_blocks_a_scan():
    shop, subject = confirmed_by_sms()
    client = UserFactory(phone=PHONE, verified=True)
    services.attach_client(client)
    assert [row["id"] for row in client_for(client).get(URL).json()["results"]] == [subject.pk]
    assert scan(client, token_of(shop)).json()["code"] == "daily_transaction_exists"


def test_attach_skips_a_visit_that_would_duplicate_the_day():
    shop, subject = confirmed_by_sms()
    client = UserFactory(phone=PHONE, verified=True)
    # Ligne écrite par la version précédente de l'API (déploiement progressif) : sans empreinte.
    model().objects.create(
        shop_id=shop.pk,
        client=client,
        method="qr",
        status="confirmed",
        day=subject.day,
        confirmed_at=timezone.now(),
    )
    services.attach_client(client)
    subject.refresh_from_db()
    assert (subject.client_id, subject.client_phone_hash) == (None, "")


def test_unverified_account_gets_nothing():
    _, subject = confirmed_by_sms()
    services.attach_client(UserFactory(phone=PHONE))
    subject.refresh_from_db()
    assert subject.client_id is None


def test_account_deletion_erases_hash_and_pending_codes():
    client = UserFactory(phone=PHONE, verified=True)
    _, done = confirmed_by_sms()
    _, waiting, _ = pending(make_shop())
    _, other, _ = pending(make_shop(), OTHER_PHONE)
    account_services.anonymize_account(client)
    done.refresh_from_db()
    waiting.refresh_from_db()
    assert (done.client_id, done.client_phone_hash) == (client.pk, "")
    assert (waiting.status, waiting.client_phone_hash, waiting.code_hash) == ("expired", "", "")
    other.refresh_from_db()
    assert other.status == "pending"


def test_account_deletion_event_erases_the_data_again():
    client = make_client()
    shop = make_shop()
    subject = model().objects.create(
        shop_id=shop.pk,
        client=client,
        method="sms",
        day=timezone.now().date() - timedelta(days=1),
        client_phone_hash="a" * 64,
    )
    # Appel direct : d'autres tests vident le registre (son contenu au démarrage est vérifié par
    # shops/tests/test_consumer_registration.py).
    events.on_account_anonymized("evt", {"user_id": client.pk})
    subject.refresh_from_db()
    assert subject.client_phone_hash == ""


def test_initiation_after_deletion_behaves_as_for_any_number():
    client = UserFactory(phone=PHONE, verified=True)
    account_services.anonymize_account(client)
    assert initiate(make_shop()).status_code == 201
