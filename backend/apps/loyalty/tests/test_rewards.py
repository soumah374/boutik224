"""Utilisation et expiration des récompenses (BE-042)."""

import threading
from datetime import timedelta

import pytest
from django.db import transaction
from django.utils import timezone
from freezegun import freeze_time

from apps.accounts import services as account_services
from apps.accounts.tests.factories import UserFactory
from apps.core.models import OutboxEvent
from apps.core.notifications.models import Notification
from apps.loyalty import cards, events
from apps.loyalty.models import Card, Reward
from apps.shops.tests.test_realizations_concurrency import in_thread
from apps.trust.tests.helpers import client_for

from .helpers import POINTS, make_client, make_program, make_shop, services
from .test_credit import (
    HASH,
    balance,
    cancel,
    confirm,
    link,
    linked_account,
    rewards,
    unlocked_events,
    visit,
    visits,
)

pytestmark = pytest.mark.django_db(transaction=True)
EXPIRY = timedelta(days=60)


@pytest.fixture
def shop():
    shop = make_shop()
    make_program(shop, goal=3)
    return shop


@pytest.fixture
def client():
    return make_client()


def url(shop, reward_id=None) -> str:
    base = f"/api/v1/shops/{shop.pk}/rewards/"
    return base if reward_id is None else f"{base}{reward_id}/use/"


def use(shop, reward=None, user=None):
    reward = reward or Reward.objects.filter(status="unlocked").earliest("pk")
    return client_for(user or shop.owner).post(url(shop, reward.pk))


def expire() -> int:
    from apps.loyalty import reward_services

    return reward_services.expire_rewards()


# ------------------------------------------------------------------------------- utilisation
def test_using_a_reward_removes_only_its_cost(shop, client):
    visits(shop, client, count=5)
    response = use(shop)
    assert response.status_code == 200
    assert response.json()["status"] == "used"
    assert (balance(shop, client=client), rewards()) == (2, ["used"])
    assert Reward.objects.get().used_at is not None


def test_a_reward_is_used_once(shop, client):
    visits(shop, client, count=5)
    reward = Reward.objects.get()
    use(shop, reward)
    again = use(shop, reward)
    assert (again.status_code, again.json()["code"]) == (409, "reward_unavailable")
    assert balance(shop, client=client) == 2


def test_two_simultaneous_uses_count_once(shop, client):
    visits(shop, client, count=5)
    reward = Reward.objects.get()
    codes: list[int] = []
    barrier = threading.Barrier(2)

    def run():
        from django.db import connection

        barrier.wait()
        codes.append(use(shop, reward).status_code)
        connection.close()

    threads = [threading.Thread(target=run) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)
    assert sorted(codes) == [200, 409]
    assert balance(shop, client=client) == 2


def test_enough_stamps_left_unlock_the_next_reward(shop, client):
    visits(shop, client, count=7)
    use(shop)
    assert (balance(shop, client=client), rewards()) == (4, ["used", "unlocked"])
    assert len(unlocked_events()) == 2


def test_points_are_removed_in_points(client):
    shop = make_shop()
    make_program(shop, **POINTS)
    needed = -(-POINTS["goal"] // POINTS["points_per_visit"])
    visits(shop, client, count=needed + 1)
    before = balance(shop, client=client)
    use(shop)
    assert balance(shop, client=client) == before - POINTS["goal"]


def test_a_cancelled_reward_cannot_be_used(shop, client):
    first, *_ = visits(shop, client, count=3)
    reward = Reward.objects.get()
    cancel(first)
    assert use(shop, reward).status_code == 409


def test_a_visit_cancelled_after_the_use_does_not_go_below_zero(shop, client):
    first, *_ = visits(shop, client, count=3)
    use(shop)
    cancel(first)
    assert (balance(shop, client=client), rewards()) == (0, ["used"])


# ------------------------------------------------------------------------------------- droits
def test_only_the_owner_uses_and_lists_rewards(shop, client):
    visits(shop, client, count=3)
    reward = Reward.objects.get()
    other = make_shop()
    assert use(shop, reward, user=client).status_code == 403
    assert client_for(client).get(url(shop)).status_code == 403
    assert client_for().post(url(shop, reward.pk)).status_code == 401
    assert client_for().get(url(shop)).status_code == 401
    assert client_for(other.owner).post(url(other, reward.pk)).status_code == 404
    assert rewards() == ["unlocked"]


def test_the_list_shows_the_rewards_to_give_without_naming_anyone(shop, client):
    subject = visits(shop, client, count=3)[0]
    visits(shop, make_client(), count=3)
    listed = client_for(shop.owner).get(url(shop)).json()["results"]
    assert len(listed) == 2
    row = next(r for r in listed if r["id"] == Reward.objects.earliest("pk").pk)
    assert set(row) == {
        "id",
        "reward",
        "status",
        "unlocked_at",
        "expires_at",
        "used_at",
        "last_visit_at",
    }
    one = client_for(shop.owner).get(url(shop), {"transaction_id": subject.pk}).json()["results"]
    assert [r["id"] for r in one] == [row["id"]]
    assert client_for(shop.owner).get(url(shop), {"transaction_id": "x"}).status_code == 400

    use(shop, Reward.objects.earliest("pk"))
    assert len(client_for(shop.owner).get(url(shop)).json()["results"]) == 1


# --------------------------------------------------------------------------------- expiration
def test_a_reward_expires_after_60_days_with_its_stamps(shop, client):
    visits(shop, client, count=4)
    unlocked_at = Reward.objects.get().unlocked_at
    with freeze_time(unlocked_at + EXPIRY - timedelta(minutes=1)):
        assert expire() == 0
    with freeze_time(unlocked_at + EXPIRY + timedelta(minutes=1)):
        assert expire() == 1
        assert expire() == 0
    assert (balance(shop, client=client), rewards()) == (1, ["expired"])


def test_an_expired_reward_is_refused_even_before_the_task_runs(shop, client):
    visits(shop, client, count=3)
    reward = Reward.objects.get()
    with freeze_time(reward.unlocked_at + EXPIRY + timedelta(minutes=1)):
        response = use(shop, reward)
        assert client_for(shop.owner).get(url(shop)).json()["results"] == []
    assert (response.status_code, response.json()["code"]) == (409, "reward_unavailable")
    assert balance(shop, client=client) == 3


def test_a_failure_does_not_block_the_other_expirations(shop, monkeypatch):
    for _ in range(3):
        visits(shop, make_client(), count=3)
    broken = Card.objects.earliest("pk").pk
    original = cards.lock_card

    def failing(card_id):
        if card_id == broken:
            raise RuntimeError("panne")
        return original(card_id)

    monkeypatch.setattr(cards, "lock_card", failing)
    with freeze_time(timezone.now() + EXPIRY + timedelta(minutes=1)):
        assert expire() == 2


def test_the_expiration_is_scheduled(settings):
    tasks = {entry["task"] for entry in settings.CELERY_BEAT_SCHEDULE.values()}
    assert "apps.loyalty.tasks.expire_rewards" in tasks


# --------------------------------------------------------------------------- fusion des cartes
def test_a_merge_keeps_both_rewards(shop):
    """m6 : objectif 3 par numéro, puis 8 avec le compte ; chaque récompense gagnée reste due."""
    by_phone = visits(shop, count=3, phone_hash=HASH)
    services().update_program(shop.owner, shop.pk, goal=8)
    client = linked_account(by_phone[0])
    own = [visit(shop, client, ago=ago) for ago in range(10, 18)]
    Card.objects.filter(client=client).update(balance=8)
    with transaction.atomic():
        cards.unlock_reward(cards.lock_card(Card.objects.get(client=client).pk))
    link(by_phone[0])
    assert balance(shop, client=client) == 11
    assert rewards() == ["unlocked", "unlocked"]

    Card.objects.filter(client=client).update(balance=8)
    confirm(own[0])  # solde 9 : une seule des deux reste couverte après le retrait suivant
    cancel(own[0])
    kept = Reward.objects.get(status="unlocked")
    assert kept.cost == 3


def test_a_cancellation_that_leaves_the_goal_reached_unlocks_a_reward(shop):
    """m7 : la récompense trop chère est annulée, celle de l'objectif de la carte la remplace."""
    client = make_client()
    first, *_ = visits(shop, client, count=5)
    Reward.objects.update(cost=5)
    cancel(first)
    assert rewards() == ["cancelled", "unlocked"]
    assert Reward.objects.get(status="unlocked").cost == 3


def test_a_partial_visit_is_rounded_up_in_the_cost():
    """m8 : objectif de 5 points à 2 par passage, soit 3 passages."""
    shop = make_shop()
    make_program(shop, kind="points", goal=5, points_per_visit=2, reward="Une remise")
    first, *_ = visits(shop, count=3, phone_hash=HASH)
    services().stop_program(shop.owner, shop.pk)
    make_program(shop, goal=8)
    linked_account(first)
    link(first)
    assert Reward.objects.get().cost == 3


# ----------------------------------------------------------------------------------- messages
def deliver() -> None:
    handlers = {
        "loyalty.reward_unlocked": events.on_reward_unlocked,
        "loyalty.reward_used": events.on_reward_used,
    }
    for event in OutboxEvent.objects.filter(event_type__in=handlers).order_by("pk"):
        handlers[event.event_type](str(event.pk), event.payload)


def test_the_client_is_told_once_when_a_reward_is_unlocked_and_used(shop, client):
    visits(shop, client, count=3)
    use(shop)
    deliver()
    deliver()
    sent = Notification.objects.order_by("pk").values_list("user_id", "template")
    assert list(sent) == [(client.pk, "reward_unlocked"), (client.pk, "reward_used")]


def test_nobody_is_told_without_an_account(shop):
    visits(shop, count=3, phone_hash=HASH)
    use(shop)
    deliver()
    assert not Notification.objects.exists()


def test_nothing_is_unlocked_for_a_deleted_account(shop):
    client = UserFactory(verified=True)
    visits(shop, client, count=7)
    account_services.anonymize_account(client)
    use(shop)
    assert rewards() == ["used"]
    assert len(unlocked_events()) == 1


def test_a_reward_cancelled_during_its_use_is_refused(shop, client):
    """Sans verrou de la carte, l'état lu avant l'annulation l'emporterait."""
    first, *_ = visits(shop, client, count=3)
    codes: list[int] = []
    with transaction.atomic():
        cancel(first)
        thread = in_thread(lambda: codes.append(use(shop).status_code))
        thread.join(timeout=1)
        assert thread.is_alive()
    thread.join(timeout=10)
    assert codes == [409]
    assert (balance(shop, client=client), rewards()) == (2, ["cancelled"])


# ------------------------------------------------------------------------------ cartes inactives
YEAR = timedelta(days=365)


def close_inactive() -> int:
    from apps.loyalty import reward_services

    return reward_services.close_inactive_cards()


def test_stamps_are_lost_after_twelve_months_without_a_visit(shop, client):
    visits(shop, client, count=2)
    last = timezone.now()
    with freeze_time(last + YEAR - timedelta(hours=1)):
        assert close_inactive() == 0
    with freeze_time(last + YEAR + timedelta(hours=1)):
        assert close_inactive() == 1
        assert close_inactive() == 0
        assert balance(shop, client=client) == 0
        confirm(visit(shop, client))
    assert balance(shop, client=client) == 1


def test_a_recent_visit_keeps_an_old_card(shop, client):
    visits(shop, client, count=1)
    with freeze_time(timezone.now() + YEAR - timedelta(days=30)):
        confirm(visit(shop, client))
    with freeze_time(timezone.now() + YEAR + timedelta(days=1)):
        assert close_inactive() == 0
    assert balance(shop, client=client) == 2


def test_the_inactive_card_of_a_phone_number_is_deleted(shop):
    visits(shop, count=4, phone_hash=HASH)
    with freeze_time(timezone.now() + YEAR + timedelta(hours=1)):
        expire()
        assert close_inactive() == 1
    assert not Card.objects.exists()
    assert not Reward.objects.exists()


def test_a_reward_still_valid_protects_the_card(shop, client):
    visits(shop, client, count=6)
    with freeze_time(timezone.now() + YEAR + timedelta(hours=1)):
        Reward.objects.update(unlocked_at=timezone.now() - timedelta(days=10))
        assert close_inactive() == 0
    assert balance(shop, client=client) == 6


def test_a_visit_during_the_deletion_of_the_card_is_replayed(shop):
    visits(shop, count=1, phone_hash=HASH)
    subject = visit(shop, ago=1, phone_hash=HASH)
    errors: list[str] = []

    def run():
        try:
            confirm(subject)
        except RuntimeError as error:
            errors.append(str(error))

    with freeze_time(timezone.now() + YEAR + timedelta(hours=1)), transaction.atomic():
        close_inactive()
        thread = in_thread(run)
        thread.join(timeout=1)
        assert thread.is_alive()
    thread.join(timeout=10)
    assert len(errors) == 1
    confirm(subject)
    assert balance(shop, phone_hash=HASH) == 1


def test_the_closing_of_inactive_cards_is_scheduled(settings):
    tasks = {entry["task"] for entry in settings.CELERY_BEAT_SCHEDULE.values()}
    assert "apps.loyalty.tasks.close_inactive_cards" in tasks


def test_a_visit_credited_just_before_the_closing_saves_the_card(shop, client):
    visits(shop, client, count=2)
    closed: list[int] = []
    with freeze_time(timezone.now() + YEAR + timedelta(hours=1)):
        with transaction.atomic():
            confirm(visit(shop, client))
            thread = in_thread(lambda: closed.append(close_inactive()))
            thread.join(timeout=1)
            assert thread.is_alive()
        thread.join(timeout=10)
    assert closed == [0]
    assert balance(shop, client=client) == 3


# --------------------------------------------------------------------- suites de la revue QA
def test_a_merge_under_the_same_terms_keeps_every_point():
    shop = make_shop()
    make_program(shop, kind="points", goal=500, points_per_visit=150, reward="Une remise")
    first, *_ = visits(shop, count=4, phone_hash=HASH)
    use(shop)
    client = linked_account(first)
    link(first)
    assert balance(shop, client=client) == 100


def test_a_merge_never_leaves_a_reward_above_the_balance():
    shop = make_shop()
    make_program(shop, kind="points", goal=5, points_per_visit=2, reward="Une remise")
    first, *_ = visits(shop, count=5, phone_hash=HASH)
    use(shop)  # il reste 5 points, donc une récompense à 5 points : 3 passages
    services().stop_program(shop.owner, shop.pk)
    make_program(shop, goal=8)
    client = linked_account(first)
    link(first)
    assert Reward.objects.get(status="unlocked").cost == 3
    assert balance(shop, client=client) == 3


def test_a_closed_shop_unlocks_nothing_more(shop, client):
    visits(shop, client, count=6)
    account_services.anonymize_account(shop.owner)
    with freeze_time(timezone.now() + EXPIRY + timedelta(minutes=1)):
        assert expire() == 1
    assert rewards() == ["expired"]
    assert len(unlocked_events()) == 1


def test_an_expiration_waits_for_a_use_in_progress(shop, client):
    visits(shop, client, count=7)
    unlocked_at = Reward.objects.get().unlocked_at
    done: list[int] = []
    with transaction.atomic():
        with freeze_time(unlocked_at + EXPIRY - timedelta(minutes=1)):
            assert use(shop).status_code == 200
        with freeze_time(unlocked_at + EXPIRY + timedelta(minutes=1)):
            thread = in_thread(lambda: done.append(expire()))
            thread.join(timeout=1)
            assert thread.is_alive()
    thread.join(timeout=10)
    assert done == [0]
    assert (balance(shop, client=client), rewards()) == (4, ["used", "unlocked"])


def test_a_use_waits_for_the_deletion_of_the_owner(shop, client):
    visits(shop, client, count=3)
    codes: list[int] = []
    with transaction.atomic():
        account_services.anonymize_account(shop.owner)
        thread = in_thread(lambda: codes.append(use(shop).status_code))
        thread.join(timeout=1)
        assert thread.is_alive()
    thread.join(timeout=10)
    assert codes == [403]
    assert rewards() == ["unlocked"]


def test_a_use_crossing_a_merge_still_gives_the_reward(shop):
    first, *_ = visits(shop, count=3, phone_hash=HASH)
    client = linked_account(first)
    codes: list[int] = []
    with transaction.atomic():
        link(first)
        thread = in_thread(lambda: codes.append(use(shop).status_code))
        thread.join(timeout=1)
        assert thread.is_alive()
    thread.join(timeout=10)
    assert codes == [200]
    assert (balance(shop, client=client), rewards()) == (0, ["used"])


def test_a_new_card_without_a_visit_is_not_inactive(shop, client):
    card = services().open_card(shop.pk, client_id=client.pk)
    Card.objects.filter(pk=card.pk).update(balance=1)
    assert close_inactive() == 0


def test_each_reward_has_its_own_message(shop, client):
    visits(shop, client, count=6)
    use(shop)
    deliver()
    assert Notification.objects.filter(template="reward_unlocked").count() == 2


def test_the_list_gives_the_last_visit(shop, client):
    latest = visits(shop, client, count=3)[0]
    row = client_for(shop.owner).get(url(shop)).json()["results"][0]
    assert row["last_visit_at"] == latest.confirmed_at.isoformat().replace("+00:00", "Z")


def test_the_scheduled_tasks_run(shop, client):
    from apps.loyalty import tasks

    visits(shop, client, count=4)
    with freeze_time(timezone.now() + YEAR + timedelta(hours=1)):
        assert (tasks.expire_rewards(), tasks.close_inactive_cards()) == (1, 1)
    assert balance(shop, client=client) == 0


def test_a_reward_cancelled_during_its_expiration_costs_nothing(shop, client):
    first, *_ = visits(shop, client, count=3)
    done: list[int] = []
    with transaction.atomic():
        cancel(first)
        with freeze_time(timezone.now() + EXPIRY + timedelta(minutes=1)):
            thread = in_thread(lambda: done.append(expire()))
            thread.join(timeout=1)
            assert thread.is_alive()
    thread.join(timeout=10)
    assert done == [0]
    assert (balance(shop, client=client), rewards()) == (2, ["cancelled"])
