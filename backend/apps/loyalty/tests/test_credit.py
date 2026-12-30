"""Crédit automatique des passages et récompenses débloquées (BE-041)."""

import threading
from datetime import timedelta

import pytest
from django.db import transaction
from django.utils import timezone

from apps.accounts import services as account_services
from apps.accounts.models import User
from apps.accounts.tests.factories import UserFactory
from apps.core.crypto import blind_index
from apps.core.models import OutboxEvent
from apps.loyalty import events
from apps.loyalty.models import Card, Credit, Reward
from apps.shops.models import Shop
from apps.shops.tests.test_realizations_concurrency import in_thread
from apps.trust import services as trust_services
from apps.trust.models import Dispute, Transaction
from apps.trust.services import conakry_day

from .helpers import POINTS, make_client, make_program, make_shop, services

# Vraies transactions : un événement publié hors transaction serait sinon invisible.
pytestmark = pytest.mark.django_db(transaction=True)

PHONE = "+224622000111"
HASH = blind_index(PHONE)
UNLOCKED = "loyalty.reward_unlocked"


@pytest.fixture
def shop():
    shop = make_shop()
    make_program(shop, goal=3)
    return shop


@pytest.fixture
def client():
    return make_client()


def visit(shop, client=None, *, ago: int = 0, phone_hash: str = "") -> Transaction:
    """Prestation confirmée il y a `ago` jours (`transition_to` la daterait d'aujourd'hui)."""
    return Transaction.objects.create(
        shop=shop,
        client=client,
        client_phone_hash=phone_hash,
        method="qr",
        status="confirmed",
        day=conakry_day() - timedelta(days=ago),
        confirmed_at=timezone.now() - timedelta(days=ago),
    )


def payload(subject: Transaction) -> dict:
    return {
        "version": 1,
        "transaction_id": subject.pk,
        "shop_id": subject.shop_id,
        "client_id": subject.client_id,
    }


def confirm(subject: Transaction) -> None:
    events.on_transaction_confirmed("evt", payload(subject))


def cancel(subject: Transaction) -> None:
    with transaction.atomic():
        Transaction.objects.select_for_update().get(pk=subject.pk).transition_to("cancelled")
    events.on_transaction_cancelled("evt", payload(subject))


def visits(shop, client=None, *, count: int, **extra) -> list[Transaction]:
    made = [visit(shop, client, ago=ago, **extra) for ago in range(count)]
    for subject in made:
        confirm(subject)
    return made


def balance(shop, **identity) -> int:
    return Card.objects.get(shop=shop, **identity).balance


def rewards() -> list[str]:
    return list(Reward.objects.order_by("pk").values_list("status", flat=True))


def unlocked_events() -> list[dict]:
    rows = OutboxEvent.objects.filter(event_type=UNLOCKED).order_by("pk")
    return [row.payload for row in rows]


# ---------------------------------------------------------------------------------- crédit
def test_a_confirmed_visit_opens_the_card_and_adds_a_stamp(shop, client):
    confirm(visit(shop, client))
    assert balance(shop, client=client) == 1


def test_a_points_program_adds_its_points(client):
    shop = make_shop()
    make_program(shop, **POINTS)
    visits(shop, client, count=2)
    assert balance(shop, client=client) == 100


def test_the_same_event_received_twice_credits_once(shop, client):
    subject = visit(shop, client)
    confirm(subject)
    confirm(subject)
    assert balance(shop, client=client) == 1
    assert Credit.objects.count() == 1


def test_a_client_without_account_is_credited_by_phone(shop):
    confirm(visit(shop, phone_hash=HASH))
    assert balance(shop, phone_hash=HASH) == 1


def test_cards_are_separate_between_shops(shop, client):
    other = make_shop()
    make_program(other)
    confirm(visit(shop, client))
    confirm(visit(other, client))
    assert (balance(shop, client=client), balance(other, client=client)) == (1, 1)


def test_no_program_no_credit(client):
    confirm(visit(make_shop(), client))
    assert not Card.objects.exists()


def test_a_stopped_program_still_credits_its_cards_only(shop, client):
    confirm(visit(shop, client, ago=1))
    services().stop_program(shop.owner, shop.pk)
    confirm(visit(shop, client))
    confirm(visit(shop, make_client()))
    assert balance(shop, client=client) == 2
    assert Card.objects.count() == 1


def test_a_visit_confirmed_before_a_suspension_is_credited(shop, client):
    subject = visit(shop, client)
    Shop.objects.filter(pk=shop.pk).update(status="suspended")
    confirm(subject)
    assert balance(shop, client=client) == 1


def test_a_closed_shop_credits_nothing(shop, client):
    confirm(visit(shop, client, ago=1))
    late = visit(shop, client)
    account_services.anonymize_account(shop.owner)
    confirm(late)
    assert balance(shop, client=client) == 1


def test_a_deleted_client_is_not_credited(shop, client):
    subject = visit(shop, client)
    account_services.anonymize_account(client)
    confirm(subject)
    assert not Card.objects.exists()


@pytest.mark.parametrize("status", ["pending", "expired"])
def test_only_a_confirmed_visit_counts(shop, client, status):
    subject = visit(shop, client)
    Transaction.objects.filter(pk=subject.pk).update(status=status)
    confirm(subject)
    assert not Card.objects.exists()


# ------------------------------------------------------------------------------ récompense
def test_the_goal_unlocks_one_reward_and_announces_it(shop, client):
    visits(shop, client, count=2)
    assert (rewards(), unlocked_events()) == ([], [])
    confirm(visit(shop, client, ago=5))

    card = Card.objects.get()
    reward = Reward.objects.get()
    assert (reward.card_id, reward.version_id, reward.status) == (
        card.pk,
        card.version_id,
        "unlocked",
    )
    assert unlocked_events() == [
        {
            "version": 1,
            "reward_id": reward.pk,
            "card_id": card.pk,
            "shop_id": shop.pk,
            "client_id": client.pk,
        }
    ]


def test_visits_after_the_goal_are_kept_without_a_second_reward(shop, client):
    visits(shop, client, count=5)
    assert balance(shop, client=client) == 5
    assert (rewards(), len(unlocked_events())) == (["unlocked"], 1)


def test_the_goal_is_the_one_of_the_card(shop, client):
    confirm(visit(shop, client, ago=9))
    services().update_program(shop.owner, shop.pk, goal=8)
    visits(shop, client, count=2)
    assert rewards() == ["unlocked"]


def test_no_reward_without_its_announcement(shop, client, monkeypatch):
    from apps.loyalty import cards

    visits(shop, client, count=2)
    last = visit(shop, client, ago=5)

    def broken(*args):
        raise RuntimeError("panne")

    with monkeypatch.context() as patch:
        patch.setattr(cards, "publish_event", broken)
        with pytest.raises(RuntimeError):
            confirm(last)
    assert (balance(shop, client=client), rewards()) == (2, [])
    confirm(last)
    assert rewards() == ["unlocked"]


# ------------------------------------------------------------------------------ annulation
def test_a_cancelled_visit_loses_its_credit_once(shop, client):
    first, _ = visits(shop, client, count=2)
    cancel(first)
    events.on_transaction_cancelled("evt", payload(first))
    confirm(first)  # événement de confirmation rejoué après l'annulation
    assert balance(shop, client=client) == 1


def test_a_cancellation_received_before_the_confirmation(shop, client):
    subject = visit(shop, client)
    cancel(subject)
    confirm(subject)
    assert not Credit.objects.exists()


def test_falling_below_the_goal_withdraws_the_reward(shop, client):
    first, *_ = visits(shop, client, count=3)
    cancel(first)
    assert (balance(shop, client=client), rewards()) == (2, ["cancelled"])
    confirm(visit(shop, client, ago=9))
    assert rewards() == ["cancelled", "unlocked"]


def test_the_reward_stays_when_the_goal_is_still_reached(shop, client):
    first, *_ = visits(shop, client, count=4)
    cancel(first)
    assert (balance(shop, client=client), rewards()) == (3, ["unlocked"])


def test_an_accepted_dispute_removes_the_credit(shop, client):
    subject = visit(shop, client)
    confirm(subject)
    dispute = Dispute.objects.create(transaction=subject, reason="")
    trust_services.decide_dispute(
        dispute.pk, accepted=True, moderator=UserFactory(verified=True, is_staff=True)
    )
    event = OutboxEvent.objects.get(event_type="transaction.cancelled")
    events.on_transaction_cancelled("evt", event.payload)
    assert balance(shop, client=client) == 0


# --------------------------------------------------------- compte créé après des passages
def link(subject: Transaction) -> None:
    subject.refresh_from_db()
    events.on_client_linked("evt", payload(subject))


def test_an_account_created_later_keeps_its_stamps(shop):
    subject, _ = visits(shop, count=2, phone_hash=HASH)
    client = UserFactory(phone=PHONE, verified=True)
    trust_services.attach_client(client)
    link(subject)
    link(subject)
    assert Card.objects.count() == 1
    assert balance(shop, client=client) == 2


def test_two_cards_of_the_same_person_are_merged(shop):
    by_phone, _ = visits(shop, count=2, phone_hash=HASH)
    client = UserFactory(phone=PHONE, verified=True)
    card = services().open_card(shop.pk, client_id=client.pk)
    Transaction.objects.filter(pk=by_phone.pk).update(client=client)
    link(by_phone)

    assert list(Card.objects.values_list("pk", "balance")) == [(card.pk, 2)]
    confirm(visit(shop, client, ago=9))
    assert rewards() == ["unlocked"]
    cancel(by_phone)  # le crédit a suivi la carte
    assert (balance(shop, client=client), rewards()) == (2, ["cancelled"])


def test_a_merge_between_stamps_and_points_counts_visits(shop):
    by_phone, _ = visits(shop, count=2, phone_hash=HASH)
    services().stop_program(shop.owner, shop.pk)
    make_program(shop, **POINTS)
    client = UserFactory(phone=PHONE, verified=True)
    services().open_card(shop.pk, client_id=client.pk)
    Transaction.objects.filter(pk=by_phone.pk).update(client=client)
    link(by_phone)
    assert balance(shop, client=client) == 100
    cancel(by_phone)
    assert balance(shop, client=client) == 50


def test_two_unlocked_cards_merge_into_a_single_reward(shop):
    by_phone, *_ = visits(shop, count=3, phone_hash=HASH)
    client = UserFactory(phone=PHONE, verified=True)
    # Carte du compte alimentée sans passer par le crédit, qui aurait déjà fusionné.
    card = services().open_card(shop.pk, client_id=client.pk)
    Card.objects.filter(pk=card.pk).update(balance=3)
    Reward.objects.create(card=card, version=card.version)
    Transaction.objects.filter(pk=by_phone.pk).update(client=client)
    link(by_phone)
    assert balance(shop, client=client) == 6
    assert sorted(rewards()) == ["cancelled", "unlocked"]


def test_a_scan_finds_the_card_opened_by_phone(shop):
    """L'empreinte des passages est oubliée après un délai, pas celle de la carte."""
    visits(shop, count=1, phone_hash=HASH)
    client = UserFactory(phone=PHONE, verified=True)
    confirm(visit(shop, client, ago=5))
    assert balance(shop, client=client) == 2


def test_deleting_the_account_merges_its_cards_without_a_reward(shop):
    visits(shop, count=2, phone_hash=HASH)
    client = UserFactory(phone=PHONE, verified=True)
    card = services().open_card(shop.pk, client_id=client.pk)
    Card.objects.filter(pk=card.pk).update(balance=2)

    account_services.anonymize_account(client)

    assert list(Card.objects.values_list("client_id", "phone_hash")) == [(client.pk, "")]
    assert (rewards(), unlocked_events()) == ([], [])


# ----------------------------------------------------------------------------- concurrence
def _run_all(*actions) -> list:
    errors: list = []
    barrier = threading.Barrier(len(actions))

    def guarded(action):
        def run():
            barrier.wait()
            try:
                action()
            except Exception as error:  # noqa: BLE001 - remonté dans l'assertion
                errors.append(repr(error))

        return run

    threads = [in_thread(guarded(action)) for action in actions]
    for thread in threads:
        thread.join(timeout=20)
        assert not thread.is_alive()
    return errors


def test_simultaneous_visits_are_all_counted_and_unlock_once(shop, client):
    subjects = [visit(shop, client, ago=ago) for ago in range(5)]
    assert _run_all(*[lambda s=s: confirm(s) for s in subjects]) == []
    assert balance(shop, client=client) == 5
    assert len(unlocked_events()) == 1


def test_a_cancellation_waits_for_the_credit_in_progress(shop, client):
    """Sans verrou de la prestation, le crédit écrit après l'annulation resterait."""
    subject = visit(shop, client)

    def decide():
        cancel(subject)

    with transaction.atomic():
        confirm(subject)
        thread = in_thread(decide)
        thread.join(timeout=1)
        assert thread.is_alive(), "l'annulation n'a pas attendu le crédit"
    thread.join(timeout=10)
    assert balance(shop, client=client) == 0


@pytest.mark.parametrize("by_phone", [False, True])
def test_crediting_waits_for_the_deletion_of_the_client(shop, by_phone):
    client = UserFactory(phone=PHONE, verified=True)
    subject = visit(shop, phone_hash=HASH) if by_phone else visit(shop, client)

    with transaction.atomic():
        account_services.anonymize_account(User.objects.get(pk=client.pk))
        thread = in_thread(lambda: confirm(subject))
        thread.join(timeout=1)
        assert thread.is_alive(), "le crédit n'a pas attendu la suppression"
    thread.join(timeout=10)
    assert not Card.objects.exists()


def test_an_unverified_number_does_not_take_over_a_card(shop):
    visits(shop, count=1, phone_hash=HASH)
    stranger = UserFactory(phone=PHONE)
    confirm(visit(shop, stranger, ago=5))
    assert (balance(shop, phone_hash=HASH), balance(shop, client=stranger)) == (1, 1)


def test_the_same_cancellation_handled_twice_at_once_withdraws_once(shop, client):
    first, _ = visits(shop, client, count=2)
    Transaction.objects.filter(pk=first.pk).update(status="cancelled")

    with transaction.atomic():
        events.on_transaction_cancelled("evt", payload(first))
        thread = in_thread(lambda: events.on_transaction_cancelled("evt", payload(first)))
        thread.join(timeout=1)
        assert thread.is_alive()
    thread.join(timeout=10)
    assert balance(shop, client=client) == 1


def test_a_credit_waits_for_a_withdrawal_on_the_same_card(shop, client):
    first, _ = visits(shop, client, count=2)
    Transaction.objects.filter(pk=first.pk).update(status="cancelled")
    late = visit(shop, client, ago=9)

    with transaction.atomic():
        events.on_transaction_cancelled("evt", payload(first))
        thread = in_thread(lambda: confirm(late))
        thread.join(timeout=1)
        assert thread.is_alive()
    thread.join(timeout=10)
    assert balance(shop, client=client) == 2


# --------------------------------------------------------------- suites de la revue QA
def linked_account(subject: Transaction) -> User:
    """Compte au même numéro, avec sa propre carte, rattaché à la prestation `subject`."""
    client = UserFactory(phone=PHONE, verified=True)
    services().open_card(subject.shop_id, client_id=client.pk)
    Transaction.objects.filter(pk=subject.pk).update(client=client)
    return client


@pytest.mark.parametrize("terms", [{"goal": 8}, POINTS])
def test_a_merge_keeps_a_reward_already_earned(shop, terms):
    first, *_ = visits(shop, count=3, phone_hash=HASH)
    services().stop_program(shop.owner, shop.pk)
    make_program(shop, **terms)
    client = linked_account(first)
    link(first)

    reward = Reward.objects.get()
    assert (reward.status, reward.card.client_id) == ("unlocked", client.pk)
    assert reward.cost == reward.card.balance  # trois passages, dans l'unité de la carte gardée
    confirm(visit(shop, client, ago=9))
    assert (rewards(), len(unlocked_events())) == (["unlocked"], 1)
    cancel(first)
    assert rewards() == ["unlocked"]
    cancel(Transaction.objects.exclude(pk=first.pk).earliest("pk"))
    assert rewards() == ["cancelled"]


def test_linking_an_account_can_reach_the_goal(shop):
    first, _ = visits(shop, count=2, phone_hash=HASH)
    client = linked_account(first)
    Card.objects.filter(client=client).update(balance=1)
    link(first)
    assert (balance(shop, client=client), rewards()) == (3, ["unlocked"])


def test_linking_ignores_an_unverified_number(shop):
    first, _ = visits(shop, count=2, phone_hash=HASH)
    stranger = UserFactory(phone=PHONE)
    Transaction.objects.filter(pk=first.pk).update(client=stranger)
    link(first)
    assert balance(shop, phone_hash=HASH) == 2


def test_only_the_card_of_the_visited_shop_is_taken_over(shop):
    other = make_shop()
    make_program(other)
    visits(other, count=1, phone_hash=HASH)
    first = visits(shop, count=1, phone_hash=HASH)[0]
    client = linked_account(first)
    link(first)
    confirm(visit(shop, client, ago=5))
    assert balance(other, phone_hash=HASH) == 1


def test_a_cancellation_after_the_deletion_announces_nothing(shop):
    first, *_ = visits(shop, count=2, phone_hash=HASH)
    client = UserFactory(phone=PHONE, verified=True)
    card = services().open_card(shop.pk, client_id=client.pk)
    Card.objects.filter(pk=card.pk).update(balance=4)
    account_services.anonymize_account(client)
    cancel(first)
    assert Card.objects.get().balance == 5
    assert (rewards(), unlocked_events()) == ([], [])


def test_a_balance_never_goes_below_zero(shop, client):
    first = visits(shop, client, count=1)[0]
    Card.objects.update(balance=0)  # remise à zéro après une récompense (BE-042)
    cancel(first)
    assert balance(shop, client=client) == 0


def _raises_later(action) -> tuple[threading.Thread, list]:
    errors: list = []

    def run():
        try:
            action()
        except RuntimeError as error:
            errors.append(str(error))

    thread = in_thread(run)
    thread.join(timeout=1)
    assert thread.is_alive()
    return thread, errors


def test_a_cancellation_crossing_a_merge_is_replayed(shop):
    first, _ = visits(shop, count=2, phone_hash=HASH)
    client = linked_account(first)
    Transaction.objects.filter(pk=first.pk).update(status="cancelled")
    first.refresh_from_db()

    with transaction.atomic():
        link(first)
        thread, errors = _raises_later(
            lambda: events.on_transaction_cancelled("evt", payload(first))
        )
    thread.join(timeout=10)
    assert errors == ["Carte fusionnée entre-temps : à rejouer."]
    events.on_transaction_cancelled("evt", payload(first))
    assert balance(shop, client=client) == 1


def test_a_credit_crossing_the_link_of_an_account_is_replayed(shop):
    subject = visit(shop, phone_hash=HASH)
    client = UserFactory(phone=PHONE, verified=True)
    with transaction.atomic():
        Transaction.objects.filter(pk=subject.pk).update(client=client)
        thread, errors = _raises_later(lambda: confirm(subject))
    thread.join(timeout=10)
    assert errors == ["Compte rattaché entre-temps : à rejouer."]
    confirm(subject)
    assert balance(shop, client=client) == 1


def test_a_credit_by_phone_waits_for_the_account_of_this_number(shop):
    """La suppression et le rattachement tiennent le compte avant la prestation."""
    subject = visit(shop, phone_hash=HASH)
    client = UserFactory(phone=PHONE, verified=True)
    with transaction.atomic():
        User.objects.select_for_update().get(pk=client.pk)
        thread = in_thread(lambda: confirm(subject))
        thread.join(timeout=1)
        assert thread.is_alive()
    thread.join(timeout=10)
    assert balance(shop, phone_hash=HASH) == 1
