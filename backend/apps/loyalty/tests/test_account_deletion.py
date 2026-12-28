"""Suppression d'un compte : programme arrêté et vidé, cartes sans donnée personnelle (BE-040)."""

import pytest

from apps.accounts import services as account_services
from apps.core.crypto import blind_index
from apps.loyalty import events

from .helpers import client_for, make_client, make_program, make_shop, models, services

pytestmark = pytest.mark.django_db


def delete_account(user):
    response = client_for(user).delete("/api/v1/me/")
    assert response.status_code == 204, response.content


def assert_erased(shop):
    assert not models().Program.objects.filter(shop=shop, status="active").exists()
    assert set(models().ProgramVersion.objects.values_list("reward", flat=True)) == {""}


def test_owner_deletion_stops_the_program_and_erases_its_texts():
    shop = make_shop()
    make_program(shop, reward="Chez Kadiatou Sylla")
    services().stop_program(shop.owner, shop.pk)
    make_program(shop, reward="Demandez Kadiatou")
    services().update_program(shop.owner, shop.pk, reward="Demandez Madame Sylla")

    delete_account(shop.owner)

    assert_erased(shop)


def test_owner_is_not_deleted_if_the_program_cannot_be_erased(monkeypatch):
    shop = make_shop()
    make_program(shop)

    def broken(user_id):
        raise RuntimeError("panne")

    monkeypatch.setattr(services(), "erase_owner_program", broken)
    with pytest.raises(RuntimeError):
        account_services.anonymize_account(shop.owner)
    shop.owner.refresh_from_db()
    assert not shop.owner.is_anonymized


def test_anonymized_event_erases_the_program_and_can_be_replayed():
    shop = make_shop()
    make_program(shop)
    # Appel direct : d'autres tests vident le registre (son contenu est vérifié au démarrage par
    # `shops/tests/test_consumer_registration.py`).
    for _ in range(2):
        events.on_account_anonymized("evt", {"user_id": shop.owner_id})

    assert_erased(shop)


def test_deleted_client_leaves_cards_without_personal_data():
    shop, other_shop, client = make_shop(), make_shop(), make_client()
    make_program(shop)
    make_program(other_shop)
    phone_hash = client.phone_hash
    assert phone_hash == blind_index(client.phone)
    stranger = blind_index("+224664000999")
    account_card = services().open_card(shop.pk, client_id=client.pk)
    services().open_card(shop.pk, phone_hash=phone_hash)  # ouverte par SMS, en double
    sms_card = services().open_card(other_shop.pk, phone_hash=phone_hash)
    kept = services().open_card(shop.pk, phone_hash=stranger)

    delete_account(client)

    cards = models().Card.objects
    assert not cards.filter(phone_hash=phone_hash).exists()
    assert set(cards.filter(client_id=client.pk).values_list("pk", flat=True)) == {
        account_card.pk,
        sms_card.pk,
    }
    assert cards.get(pk=kept.pk).phone_hash == stranger


def test_erasing_without_phone_hash_leaves_account_cards_alone():
    shop, client = make_shop(), make_client()
    make_program(shop)
    card = services().open_card(shop.pk, client_id=client.pk)

    services().erase_client_cards(make_client().pk, "")

    assert models().Card.objects.get(pk=card.pk).client_id == client.pk
