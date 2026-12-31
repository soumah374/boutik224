"""Solde de fidélité envoyé après chaque passage (BE-043)."""

import logging
from datetime import UTC, datetime

import pytest
import redis
from django.db import connection
from django.utils import timezone
from freezegun import freeze_time

from apps.accounts import services as account_services
from apps.accounts.tests.factories import UserFactory
from apps.core import redis_client
from apps.core.events import handlers_for
from apps.core.exceptions import DomainError
from apps.core.models import Notification, OutboxEvent
from apps.core.notifications import delivery, fcm, templates
from apps.core.sms import SmsTemporaryError
from apps.core.sms_providers import InMemorySmsSender
from apps.core.tests.durations import enter
from apps.core.tests.notification_helpers import fcm_token, session
from apps.loyalty import reward_services, tasks
from apps.loyalty.models import Card, Reward
from apps.trust import services as trust_services
from apps.trust.tests.sms_helpers import PHONE, pending

from .helpers import POINTS, make_program, make_shop
from .test_credit import cancel, visits

pytestmark = pytest.mark.django_db(transaction=True)
QUEUE: list[int] = []


@pytest.fixture
def shop():
    shop = make_shop(name="Chez Mariama")
    make_program(shop, goal=3)
    return shop


@pytest.fixture
def push(monkeypatch):
    sent: list[str] = []

    def send(token, *, title, body, data, key):
        sent.append(body)
        return fcm.Outcome.SENT

    monkeypatch.setattr(fcm, "is_configured", lambda: True)
    monkeypatch.setattr(fcm, "send", send)
    return sent


@pytest.fixture(autouse=True)
def _queued(monkeypatch):
    """La tâche est mise en file puis exécutée par `run`, comme par le worker."""
    QUEUE.clear()
    monkeypatch.setattr(tasks.send_balance_sms, "delay", QUEUE.append)


def run() -> None:
    """Relaie les événements en attente jusqu'au bout, puis envoie."""
    while events := list(OutboxEvent.objects.filter(published_at=None).order_by("pk")):
        for event in events:
            for handler in handlers_for(event.event_type):
                handler(str(event.pk), event.payload)
            OutboxEvent.objects.filter(pk=event.pk).update(published_at=timezone.now())
    while QUEUE:
        tasks.send_balance_sms(QUEUE.pop(0))
    for pk in Notification.objects.filter(state="pending").values_list("pk", flat=True):
        delivery.deliver(pk)


def balances() -> list[tuple[str, str]]:
    return [(m.to, m.message) for m in InMemorySmsSender.sent if "fidélité" in m.message]


def confirmed(shop, phone=PHONE):
    _, created, code = pending(shop, phone)
    return trust_services.confirm_by_code(shop.owner, shop.pk, created.pk, code)


# ------------------------------------------------------------------------------ canal choisi
def test_a_client_without_an_account_gets_the_balance_by_sms(shop):
    confirmed(shop)
    run()
    assert balances() == [
        (PHONE, 'Boutik224 : Votre fidélité chez "Chez Mariama" : 1 tampon sur 3.')
    ]


def test_a_client_without_push_gets_an_sms(shop):
    client = UserFactory(verified=True)
    visits(shop, client, count=1)
    run()
    assert [to for to, _ in balances()] == [client.phone]


def test_a_client_with_push_gets_no_sms(shop, push):
    client, device, _ = session(UserFactory(verified=True))
    from apps.core.notifications import services as notification_services

    assert notification_services.register_token(client.pk, device.pk, fcm_token("a"))
    visits(shop, client, count=1)
    run()
    assert push == ['Votre fidélité chez "Chez Mariama" : 1 tampon sur 3.']
    assert balances() == []


def test_points_and_a_reward_to_collect(shop):
    other = make_shop(name="Couture Bah")
    make_program(other, **POINTS)
    client = UserFactory(verified=True)
    visits(other, client, count=1)
    run()
    assert balances()[0][1].endswith("50 points sur 500.")

    winner = UserFactory(verified=True)
    with freeze_time("2027-01-01 10:00:00"):
        visits(shop, winner, count=3)
        run()
    assert balances()[1][1].endswith("3 tampons sur 3. Récompense à prendre avant le 02/03.")


def test_the_message_gives_the_first_reward_to_end_whatever_the_order_of_unlocking(shop):
    client = UserFactory(verified=True)
    with freeze_time("2027-01-01 10:00:00"):
        visits(shop, client, count=3)
        run()
    enter("reward_validity", 10, at=datetime(2027, 1, 2, tzinfo=UTC))
    card = Card.objects.get(shop=shop, client=client)
    with freeze_time("2027-01-03 10:00:00"):  # seconde récompense, comme après une fusion
        Reward.objects.create(card=card, version=card.version, cost=3)

    with freeze_time("2027-01-04 10:00:00"):
        visits(shop, client, count=1)
        run()

    assert balances()[-1][1].endswith("Récompense à prendre avant le 13/01.")


# ----------------------------------------------------------------------------------- une fois
def test_a_replay_sends_nothing_more(shop):
    confirmed(shop)
    run()
    OutboxEvent.objects.update(published_at=None)
    run()
    assert len(balances()) == 1


def test_a_cancelled_visit_sends_no_balance(shop):
    client = UserFactory(verified=True)
    subject = visits(shop, client, count=1)[0]
    cancel(subject)
    run()
    assert balances() == []


def test_no_program_no_message():
    confirmed(make_shop())
    run()
    assert balances() == []


# ------------------------------------------------------------------------------------- quotas
def test_one_balance_sms_per_client_and_day(shop):
    other = make_shop()
    make_program(other)
    with freeze_time("2027-01-04 10:00:00"):
        confirmed(shop)
        confirmed(other)
        run()
        assert len(balances()) == 1
    with freeze_time("2027-01-05 08:00:00"):  # moins de 24 h après, mais un autre jour
        confirmed(shop)
        run()
    assert len(balances()) == 2


def test_the_quota_also_covers_clients_with_an_account(shop):
    client = UserFactory(verified=True)
    visits(shop, client, count=2)
    run()
    assert len(balances()) == 1
    assert Notification.objects.filter(reason="sms_quota").count() == 1


def test_the_daily_total_is_capped(shop, settings, caplog):
    settings.BALANCE_SMS_DAILY_LIMIT = 2
    for _ in range(3):
        visits(shop, UserFactory(verified=True), count=1)
    with caplog.at_level(logging.WARNING):
        run()
    assert len(balances()) == 2
    assert "balance_sms_daily_limit_reached" in caplog.text


def test_no_sms_when_the_quota_cannot_be_checked(shop, monkeypatch):
    client = UserFactory(verified=True)
    visits(shop, client, count=1)

    def broken():
        raise redis.ConnectionError("panne")

    monkeypatch.setattr("apps.core.rate_limit.get_redis", broken)
    run()
    assert balances() == []


# ------------------------------------------------------------- numéro d'un client sans compte
def stored() -> dict[str, str]:
    client = redis_client.get_redis()
    return {str(k): str(client.get(k)) for k in client.scan_iter("trust:visit:phone:*")}


def test_the_number_is_encrypted_then_erased_after_the_message(shop):
    confirmed(shop)
    kept = stored()
    assert len(kept) == 1
    assert PHONE[4:] not in str(kept)
    ttl = redis_client.get_redis().ttl(next(iter(kept)))
    assert 0 < ttl <= 25 * 3600
    run()
    assert stored() == {}


def test_the_number_of_an_account_is_not_kept(shop):
    UserFactory(phone=PHONE, verified=True)
    confirmed(shop)
    run()
    assert stored() == {}
    assert [to for to, _ in balances()] == [PHONE]


def test_deleting_the_account_erases_the_number(shop):
    client = UserFactory(phone=PHONE, verified=True)
    pending(shop)
    assert len(stored()) == 1
    account_services.anonymize_account(client)
    assert stored() == {}


def test_nothing_personal_is_written_or_logged(shop, caplog):
    with caplog.at_level(logging.DEBUG):
        confirmed(shop)
        run()
    payloads = str(list(OutboxEvent.objects.values_list("payload", flat=True)))
    with connection.cursor() as cursor:
        cursor.execute("SELECT string_agg(context::text, '') FROM core_notification")
        contexts = str(cursor.fetchone())
    for text in (payloads, contexts, caplog.text):
        assert PHONE[4:] not in text


def test_a_lost_number_or_a_provider_failure_is_not_an_error(shop, monkeypatch):
    confirmed(shop)
    redis_client.get_redis().delete(*stored())
    run()
    assert balances() == []

    def fail(*args, **kwargs):
        raise SmsTemporaryError("panne")

    confirmed(shop, "+224622990033")
    monkeypatch.setattr("apps.loyalty.balance_services.send_sms", fail)
    run()
    assert Card.objects.count() == 2
    assert stored() == {}


# -------------------------------------------------------------------------------------- texte
@pytest.mark.parametrize("name", ["A" * 200, "Çà et là – ‮\n http://x.gn 622 99 00 11"])
def test_the_message_fits_in_one_sms(name):
    from apps.loyalty.balance_services import message_context

    template = templates.TEMPLATES["loyalty_balance"]
    context = message_context(name, balance=123_456, goal=100_000, kind="points", reward="02/03")
    assert set(context) == template.params
    text = templates.sms_text(template.body(context))
    assert len(text) <= 160
    assert templates.is_gsm7(text)
    assert template.sms_allowed


def test_the_sending_runs_on_its_own_queue(settings):
    route = settings.CELERY_TASK_ROUTES["apps.loyalty.tasks.send_balance_sms"]
    assert route == {"queue": settings.NOTIFICATIONS_QUEUE}


# --------------------------------------------------------------------- suites de la revue QA
def test_the_deadline_is_the_one_of_the_reward_and_never_a_past_one(shop):
    client = UserFactory(verified=True)
    with freeze_time("2027-01-01 10:00:00"):
        visits(shop, client, count=3)
        run()
    with freeze_time("2027-02-28 10:00:00"):
        visits(shop, client, count=1)
        run()
    with freeze_time("2027-04-01 10:00:00"):  # expirée, la tâche n'est pas encore passée
        visits(shop, client, count=1)
        run()
    texts = [text for _, text in balances()]
    assert texts[1].endswith("4 tampons (objectif : 3). Récompense à prendre avant le 02/03.")
    assert texts[2].endswith("5 tampons (objectif : 3).")


def test_a_used_reward_is_no_longer_announced(shop):
    client = UserFactory(verified=True)
    with freeze_time("2027-01-01 10:00:00"):
        visits(shop, client, count=3)
        run()
        reward_services.use_reward(shop.owner, shop.pk, Card.objects.get().rewards.get().pk)
    with freeze_time("2027-01-02 10:00:00"):
        visits(shop, client, count=1)
        run()
    assert balances()[-1][1].endswith("1 tampon sur 3.")


def test_the_number_is_erased_when_the_shop_has_no_program():
    confirmed(make_shop())
    assert len(stored()) == 1
    run()
    assert stored() == {}


def test_the_number_is_erased_when_the_visit_is_cancelled(shop):
    subject = confirmed(shop)
    subject.refresh_from_db()
    cancel(subject)
    run()
    assert (stored(), balances()) == ({}, [])


def test_the_number_is_erased_when_the_request_expires(shop):
    with freeze_time("2027-01-04 10:00:00"):
        pending(shop)
    with freeze_time("2027-01-05 10:00:01"):
        client = redis_client.get_redis()
        client.set("trust:visit:phone:0", "témoin")
        trust_services.expire_transactions()
        assert list(stored()) == ["trust:visit:phone:0"]


def test_without_redis_the_visit_is_still_recorded_and_credited(shop, monkeypatch):
    def broken():
        raise redis.ConnectionError("panne")

    monkeypatch.setattr("apps.trust.visit_phones.get_redis", broken)
    confirmed(shop)
    run()
    assert Card.objects.get().balance == 1
    assert balances() == []


def test_a_deleted_account_gets_nothing_even_if_the_number_could_not_be_erased(shop, monkeypatch):
    client = UserFactory(phone=PHONE, verified=True)
    subject = confirmed(shop)
    kept = stored()
    account_services.anonymize_account(client)
    for key, value in kept.items():
        redis_client.get_redis().set(key, value)
    assert trust_services.take_visit_phone(subject.pk) is None


def test_the_number_is_erased_when_the_code_comes_too_late(shop):
    with freeze_time("2027-01-04 10:00:00"):
        _, late, code = pending(shop)
    with freeze_time("2027-01-05 10:00:01"), pytest.raises(DomainError):
        trust_services.confirm_by_code(shop.owner, shop.pk, late.pk, code)
    assert stored() == {}


def test_a_visit_cancelled_after_the_credit_erases_the_number(shop):
    subject = confirmed(shop)
    for event in OutboxEvent.objects.filter(event_type="transaction.confirmed"):
        for handler in handlers_for(event.event_type):
            handler(str(event.pk), event.payload)
    assert (Card.objects.get().balance, len(stored())) == (1, 1)
    subject.refresh_from_db()
    cancel(subject)
    run()
    assert (stored(), balances()) == ({}, [])
