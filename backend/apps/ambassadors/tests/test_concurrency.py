"""Le rattachement et l'activation de la même vitrine sont sérialisés par son verrou."""

import threading

import pytest
from django.db import connection, transaction

from apps.accounts.models import User
from apps.accounts.services import anonymize_account
from apps.ambassadors import services
from apps.ambassadors.models import Commission
from apps.shops import services as shop_services

from .factories import SHOP_POSITION, activate, make_ambassador, make_shop, refer

pytestmark = pytest.mark.django_db(transaction=True)


def test_an_activation_waits_for_a_referral_in_progress():
    shop = make_shop()
    done = threading.Event()

    def run() -> None:
        try:
            activate(shop)
            done.set()
        finally:
            connection.close()

    with transaction.atomic():
        shop_services.lock_owner_shop(shop.owner_id)
        thread = threading.Thread(target=run)
        thread.start()
        assert not done.wait(0.5)
    thread.join(timeout=10)
    assert done.is_set()


@pytest.mark.parametrize("trigger", ["visit", "event"])
def test_nothing_is_due_when_the_ambassador_is_deleting_the_account(trigger):
    """Le compte est relu sous verrou : une suppression en cours compte déjà."""
    ambassador, shop = make_ambassador(), make_shop()
    refer(ambassador, shop)
    if trigger == "event":
        services.record_field_visit(ambassador.user, shop.pk, location=SHOP_POSITION)
    activate(shop)
    actor = User.objects.get(pk=ambassador.user_id)

    def run() -> None:
        try:
            if trigger == "visit":
                services.record_field_visit(actor, shop.pk, location=SHOP_POSITION)
            else:
                services.record_activation(shop.pk)
        finally:
            connection.close()

    thread = threading.Thread(target=run)
    with transaction.atomic():
        anonymize_account(User.objects.get(pk=ambassador.user_id))
        thread.start()
        thread.join(timeout=1)
    thread.join(timeout=10)

    assert not thread.is_alive()
    assert not Commission.objects.exists()
