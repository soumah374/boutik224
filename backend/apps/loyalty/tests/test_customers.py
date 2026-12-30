"""Fichier clients du professionnel (BE-044)."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.accounts import services as account_services
from apps.accounts.models import User
from apps.accounts.tests.factories import UserFactory
from apps.loyalty.models import Card
from apps.shops.models import Shop
from apps.trust.models import Transaction
from apps.trust.tests.helpers import client_for

from .helpers import make_program, make_shop
from .test_credit import HASH, PHONE, cancel, visits

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def shop():
    shop = make_shop()
    make_program(shop, goal=3)
    return shop


def url(shop) -> str:
    return f"/api/v1/shops/{shop.pk}/customers/"


def named(name, **extra):
    user = UserFactory(verified=True, **extra)
    User.objects.filter(pk=user.pk).update(full_name=name)
    return User.objects.get(pk=user.pk)


def customers(shop, **query) -> list[dict]:
    response = client_for(shop.owner).get(url(shop), query)
    assert response.status_code == 200, response.json()
    return response.json()["results"]


def names(shop, **query) -> list[str]:
    return [row["name"] for row in customers(shop, **query)]


def test_a_customer_is_described_without_the_full_number(shop):
    client = named("Mariama Diallo", phone=PHONE)
    latest = visits(shop, client, count=2)[0]
    response = client_for(shop.owner).get(url(shop))
    row = response.json()["results"][0]
    assert row == {
        "id": Card.objects.get().pk,
        "name": "Mariama Diallo",
        "phone": "+224 ******11",
        "last_visit_at": latest.confirmed_at.isoformat().replace("+00:00", "Z"),
        "balance": 2,
        "goal": 3,
        "kind": "stamps",
        "has_reward": False,
    }
    assert PHONE[4:] not in response.content.decode()
    assert response["Cache-Control"] == "no-store"


def test_a_customer_without_an_account_has_neither_name_nor_number(shop):
    visits(shop, count=1, phone_hash=HASH)
    row = customers(shop)[0]
    assert (row["name"], row["phone"], row["balance"]) == ("", None, 1)
    assert HASH not in str(row)


def test_the_owner_sees_only_their_own_customers(shop):
    other = make_shop()
    make_program(other)
    shared = named("Partagé")
    visits(shop, shared, count=2)
    visits(other, shared, count=1)
    visits(other, named("Ailleurs"), count=1)
    assert [(r["name"], r["balance"]) for r in customers(shop)] == [("Partagé", 2)]
    assert len(customers(other)) == 2


def test_nobody_else_can_read_the_customers(shop):
    visits(shop, named("Mariama"), count=1)
    hidden = make_shop()
    Shop.objects.filter(pk=hidden.pk).update(status="suspended")
    staff = UserFactory(role=User.Role.MODERATOR, is_staff=True)
    for user in (make_shop().owner, UserFactory(verified=True), staff):
        assert client_for(user).get(url(shop)).status_code == 403
        assert client_for(user).get(url(hidden)).status_code == 404
    assert client_for().get(url(shop)).status_code == 401
    assert client_for(hidden.owner).get(url(hidden)).status_code == 200


def test_a_deleted_account_disappears(shop):
    client = named("Mariama")
    visits(shop, client, count=2)
    account_services.anonymize_account(client)
    assert customers(shop) == []


def test_a_cancelled_visit_is_not_the_last_visit(shop):
    latest, older = visits(shop, named("Mariama"), count=2)
    cancel(latest)
    seen = customers(shop)[0]["last_visit_at"]
    assert seen == older.confirmed_at.isoformat().replace("+00:00", "Z")


def test_customers_are_sorted_by_last_visit_and_paginated(shop):
    for name, ago in (("Ancien", 40), ("Récent", 0), ("Moyen", 10)):
        client = named(name)
        visits(shop, client, count=1)
        Transaction.objects.filter(client=client).update(
            confirmed_at=timezone.now() - timedelta(days=ago)
        )
    first = client_for(shop.owner).get(url(shop), {"limit": 2}).json()
    second = client_for(shop.owner).get(first["next"]).json()
    seen = [r["name"] for r in first["results"] + second["results"]]
    assert seen == ["Récent", "Moyen", "Ancien"]
    assert second["next"] is None
    assert client_for(shop.owner).get(url(shop), {"cursor": "cD1hYmM="}).status_code == 404

    assert names(shop, not_seen_days=30) == ["Ancien"]
    assert names(shop, not_seen_days=5) == ["Moyen", "Ancien"]


def test_filters_by_reward_and_by_name(shop):
    visits(shop, named("Mariama Diallo"), count=3)
    visits(shop, named("Ibrahima Bah"), count=1)
    assert names(shop, has_reward="true") == ["Mariama Diallo"]
    assert names(shop, has_reward="false") == ["Ibrahima Bah"]
    assert names(shop, q="bah") == ["Ibrahima Bah"]
    assert names(shop, q="diallo", has_reward="false") == []


def test_an_expired_reward_no_longer_counts(shop):
    visits(shop, named("Mariama"), count=3)
    card = Card.objects.get()
    card.rewards.update(unlocked_at=timezone.now() - timedelta(days=61))
    assert customers(shop)[0]["has_reward"] is False
    assert names(shop, has_reward="true") == []


@pytest.mark.parametrize(
    "query",
    [{"not_seen_days": "x"}, {"not_seen_days": 0}, {"has_reward": "peut-être"}, {"q": "a" * 101}],
)
def test_an_invalid_filter_is_refused(shop, query):
    assert client_for(shop.owner).get(url(shop), query).status_code == 400


def test_a_number_cannot_be_guessed_through_the_search(shop):
    visits(shop, named("Mariama", phone=PHONE), count=1)
    for guess in (PHONE, PHONE[-2:], PHONE[4:]):
        assert names(shop, q=guess) == []


def test_the_list_costs_a_constant_number_of_queries(shop, django_assert_max_num_queries):
    for index in range(6):
        visits(shop, named(f"Client {index}"), count=3)
    with django_assert_max_num_queries(4):
        assert len(customers(shop)) == 6


def test_customers_seen_at_the_same_moment_are_all_listed(shop):
    for index in range(5):
        visits(shop, named(f"Client {index}"), count=1)
    Transaction.objects.update(confirmed_at=timezone.now())
    client, link, seen = client_for(shop.owner), f"{url(shop)}?limit=2", []
    while link:
        page = client.get(link).json()
        seen += [row["name"] for row in page["results"]]
        link = page["next"]
    assert sorted(seen) == [f"Client {index}" for index in range(5)]


# --------------------------------------------------------------------- suites de la revue QA
@pytest.mark.parametrize("written", ["Mariama +224 664 90 01 11", "Mariama 664900111"])
def test_a_number_written_in_the_name_is_masked_and_not_searchable(shop, written):
    visits(shop, named(written), count=1)
    response = client_for(shop.owner).get(url(shop))
    assert "Mariama" in response.json()["results"][0]["name"]
    assert "90 01 11" not in response.content.decode()
    assert "664900111" not in response.content.decode()
    for guess in ("664 90", "664900", "0111", "٦٦٤"):
        assert names(shop, q=guess) == []


def test_a_client_whose_only_visit_was_cancelled_is_not_a_customer(shop):
    """Le client a contesté ce passage : son nom n'est plus montré."""
    subject = visits(shop, named("Mariama"), count=1)[0]
    cancel(subject)
    assert customers(shop) == []


def test_a_used_reward_is_no_longer_to_collect(shop):
    visits(shop, named("Mariama"), count=3)
    Card.objects.get().rewards.update(status="used", used_at=timezone.now())
    assert customers(shop)[0]["has_reward"] is False
