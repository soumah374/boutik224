"""Carte de fidélité minimale et règle des versions (BE-040). BE-041 l'alimentera."""

import pytest
from django.db import IntegrityError, transaction

from apps.core.crypto import blind_index

from .helpers import make_client, make_program, make_shop, models, services

pytestmark = pytest.mark.django_db

HASH = blind_index("+224622000111")


def open_card(shop, **identity):
    return services().open_card(shop.pk, **identity)


def test_new_card_starts_empty_under_the_latest_version():
    shop = make_shop()
    version = make_program(shop)

    card = open_card(shop, client_id=make_client().pk)

    assert (card.version_id, card.balance, card.phone_hash) == (version.pk, 0, "")


def test_opening_twice_returns_the_same_card():
    shop, client = make_shop(), make_client()
    make_program(shop)

    assert open_card(shop, client_id=client.pk).pk == open_card(shop, client_id=client.pk).pk


def test_goal_change_applies_to_new_cards_only():
    shop, first, second = make_shop(), make_client(), make_client()
    make_program(shop)
    old = open_card(shop, client_id=first.pk)

    services().update_program(shop.owner, shop.pk, goal=5, reward="Deux coupes")

    old = open_card(shop, client_id=first.pk)
    new = open_card(shop, client_id=second.pk)
    assert (old.version.goal, old.version.reward) == (10, "Une coupe offerte")
    assert (new.version.goal, new.version.reward) == (5, "Deux coupes")


def test_client_without_account_has_a_card_by_phone_hash():
    shop = make_shop()
    make_program(shop)

    card = open_card(shop, phone_hash=HASH)

    assert card.client_id is None
    assert open_card(shop, phone_hash=HASH).pk == card.pk


@pytest.mark.parametrize("identity", [{}, {"client_id": 1, "phone_hash": HASH}])
def test_exactly_one_identity_is_required(identity):
    with pytest.raises(ValueError, match="identité"):
        open_card(make_shop(), **identity)


def test_no_card_without_an_active_program():
    assert open_card(make_shop(), client_id=make_client().pk) is None


def test_stopped_program_keeps_its_cards_and_opens_no_new_one():
    shop, client = make_shop(), make_client()
    make_program(shop)
    card = open_card(shop, client_id=client.pk)

    services().stop_program(shop.owner, shop.pk)

    assert open_card(shop, client_id=client.pk).pk == card.pk
    assert open_card(shop, client_id=make_client().pk) is None


def test_card_of_a_stopped_program_keeps_its_terms_under_a_new_program():
    shop, client = make_shop(), make_client()
    old = make_program(shop)
    open_card(shop, client_id=client.pk)
    services().stop_program(shop.owner, shop.pk)
    new = make_program(shop, goal=4)

    assert open_card(shop, client_id=client.pk).version_id == old.pk
    assert open_card(shop, client_id=make_client().pk).version_id == new.pk


def test_cards_are_separate_between_shops():
    first, second, client = make_shop(), make_shop(), make_client()
    make_program(first)
    make_program(second)

    assert open_card(first, client_id=client.pk).pk != open_card(second, client_id=client.pk).pk


@pytest.mark.parametrize("by_phone", [False, True])
def test_database_refuses_a_second_card(by_phone):
    shop = make_shop()
    version = make_program(shop)
    identity = {"phone_hash": HASH} if by_phone else {"client": make_client()}
    row = {"shop_id": shop.pk, "version": version, **identity}
    models().Card.objects.create(**row)

    with pytest.raises(IntegrityError, match="loyalty_one_card"), transaction.atomic():
        models().Card.objects.create(**row)


@pytest.mark.parametrize("both", [False, True])
def test_database_requires_exactly_one_identity(both):
    shop = make_shop()
    version = make_program(shop)
    identity = {"client": make_client(), "phone_hash": HASH} if both else {}

    with pytest.raises(IntegrityError, match="loyalty_card_identity"), transaction.atomic():
        models().Card.objects.create(shop_id=shop.pk, version=version, **identity)
