"""Le rattachement et l'activation de la même vitrine sont sérialisés par son verrou."""

import threading

import pytest
from django.db import connection, transaction

from apps.shops import services as shop_services

from .factories import activate, make_shop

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
