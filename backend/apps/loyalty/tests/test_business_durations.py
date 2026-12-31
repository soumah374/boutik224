"""Validité des récompenses et inactivité des cartes réglables (BE-065) : jamais raccourcies
pour un droit déjà né."""

from datetime import UTC, datetime, timedelta

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from freezegun import freeze_time

from apps.core.notifications import templates
from apps.core.notifications.models import Notification
from apps.core.tests.durations import enter
from apps.loyalty import customer_selectors, events, reward_services
from apps.loyalty.models import Card, Reward
from apps.trust.tests.helpers import client_for

from .helpers import make_client, make_program, make_shop
from .test_credit import balance, confirm, visit, visits

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def shop():
    shop = make_shop()
    make_program(shop, goal=3)
    return shop


def reward_of(client) -> Reward:
    return Reward.objects.get(card__client=client)


def rewards_url(shop) -> str:
    return f"/api/v1/shops/{shop.pk}/rewards/"


def test_a_shorter_validity_applies_to_the_next_rewards_only(shop):
    before, after = make_client(), make_client()
    visits(shop, before, count=3)
    enter("reward_validity", 10)
    visits(shop, after, count=3)
    old, new = reward_of(before), reward_of(after)

    listed = client_for(shop.owner).get(rewards_url(shop)).json()["results"]

    ends = {row["id"]: row["expires_at"][:10] for row in listed}
    assert ends[old.pk] == f"{old.unlocked_at + timedelta(days=60):%Y-%m-%d}"
    assert ends[new.pk] == f"{new.unlocked_at + timedelta(days=10):%Y-%m-%d}"
    with freeze_time(timezone.now() + timedelta(days=11)):
        assert reward_services.expire_rewards() == 1
        assert [row.pk for row in reward_services.usable_rewards(shop.owner, shop.pk)] == [old.pk]
        (row, _) = sorted(
            customer_selectors.customers(shop.owner, shop.pk), key=lambda c: not c.has_reward
        )
        assert row.client_id == before.pk and row.has_reward
        response = client_for(shop.owner).post(f"{rewards_url(shop)}{old.pk}/use/")
    assert response.status_code == 200, response.json()
    assert response.json()["expires_at"][:10] == ends[old.pk]


def test_a_longer_validity_does_not_revive_nor_extend_an_older_reward(shop):
    client = make_client()
    visits(shop, client, count=3)
    enter("reward_validity", 120)

    with freeze_time(timezone.now() + timedelta(days=61)):
        assert reward_services.expire_rewards() == 1

    assert reward_of(client).status == "expired"


def test_the_reward_message_gives_its_own_validity(shop):
    client = make_client()
    visits(shop, client, count=3)
    reward = reward_of(client)
    enter("reward_validity", 10)

    events.on_reward_unlocked("e1", {"client_id": client.pk, "reward_id": reward.pk})

    notification = Notification.objects.get(user=client, template="reward_unlocked")
    template = templates.TEMPLATES["reward_unlocked"]
    assert template.body(notification.context).endswith("valable 60 jours.")
    assert template.body({}) == "Une récompense vous attend en boutique."  # message déjà en file


def test_a_shorter_inactivity_keeps_the_stamps_of_the_visits_already_made(shop):
    before, after = make_client(), make_client()
    visits(shop, before, count=2)
    enter("card_inactivity", 90)
    visits(shop, after, count=2)

    with freeze_time(timezone.now() + timedelta(days=91)):
        assert reward_services.close_inactive_cards() == 1

    assert (balance(shop, client=before), balance(shop, client=after)) == (2, 0)
    with freeze_time(timezone.now() + timedelta(days=366)):
        assert reward_services.close_inactive_cards() == 1
    assert balance(shop, client=before) == 0
    assert Card.objects.count() == 2


def test_the_rewards_list_reads_the_validity_once(shop):
    enter("reward_validity", 30)
    visits(shop, make_client(), count=3)
    client = client_for(shop.owner)
    with CaptureQueriesContext(connection) as one:
        client.get(rewards_url(shop))
    for _ in range(2):
        visits(shop, make_client(), count=3)
    with CaptureQueriesContext(connection) as three:
        assert len(client.get(rewards_url(shop)).json()["results"]) == 3

    assert len(three) == len(one)


def test_an_earlier_visit_still_protects_the_card_once_its_creation_no_longer_does(shop):
    client = make_client()
    start = datetime(2027, 1, 1, 12, 0, tzinfo=UTC)
    for days in (0, 200):
        with freeze_time(start + timedelta(days=days)):
            confirm(visit(shop, client))
    enter("card_inactivity", 90, at=start + timedelta(days=210))

    with freeze_time(start + timedelta(days=370)):  # création + 365 jours passés
        assert reward_services.close_inactive_cards() == 0
    assert balance(shop, client=client) == 2
    with freeze_time(start + timedelta(days=566)):  # dernier passage + 365 jours passés
        assert reward_services.close_inactive_cards() == 1
