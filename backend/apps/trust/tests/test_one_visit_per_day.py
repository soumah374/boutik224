"""Un seul passage confirmé par personne, boutique et jour de CONFIRMATION (BE-033, QA 4 et 5)."""

from datetime import date

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone
from freezegun import freeze_time

from apps.accounts.tests.factories import UserFactory
from apps.core.crypto import blind_index
from apps.trust import services

from .helpers import make_client, make_shop, model, scan, token_of
from .sms_helpers import PHONE, confirm, confirmed_by_sms, pending

pytestmark = pytest.mark.django_db


def confirmed_rows():
    return model().objects.filter(status="confirmed")


def test_database_refuses_two_confirmed_visits_of_one_person_the_same_day():
    shop = make_shop()
    row = {
        "shop_id": shop.pk,
        "status": "confirmed",
        "day": timezone.now().date(),
        "confirmed_at": timezone.now(),
        "client_phone_hash": blind_index(PHONE),
    }
    model().objects.create(**row, method="sms")
    refused = pytest.raises(IntegrityError, match="trust_one_per_phone_shop_day")
    with refused, transaction.atomic():
        model().objects.create(**row, method="qr", client=make_client())


def test_scan_is_refused_when_the_account_missed_the_sms_visit():
    """Compte créé pendant la confirmation : la visite reste sans compte, mais occupe le jour."""
    shop, _ = confirmed_by_sms()
    client = UserFactory(phone=PHONE, verified=True)
    response = scan(client, token_of(shop))
    assert response.status_code == 409, response.content
    assert response.json()["code"] == "daily_transaction_exists"
    assert confirmed_rows().count() == 1


def test_the_day_is_the_day_of_the_confirmation():
    with freeze_time("2026-12-28T23:50:00Z"):
        shop, created, code = pending()
    with freeze_time("2026-12-29T00:10:00Z"):
        response = confirm(shop, created.pk, code)
    assert response.status_code == 200, response.content
    assert response.json()["day"] == "2026-12-29"
    assert model().objects.get().day == date(2026, 12, 29)


def test_scan_after_midnight_replaces_the_request_of_the_day_before():
    client = UserFactory(phone=PHONE, verified=True)
    with freeze_time("2026-12-28T23:50:00Z"):
        shop, created, code = pending()
    with freeze_time("2026-12-29T00:05:00Z"):
        assert scan(client, token_of(shop)).status_code == 201
        assert confirm(shop, created.pk, code).json()["code"] == "transaction_expired"
    assert confirmed_rows().count() == 1


def test_a_second_visit_confirmed_the_same_day_is_refused_without_account():
    with freeze_time("2026-12-28T23:50:00Z"):
        shop, first, first_code = pending()
    with freeze_time("2026-12-29T00:05:00Z"):
        _, second, second_code = pending(shop)
    with freeze_time("2026-12-29T00:10:00Z"):
        assert first.pk == second.pk or confirm(shop, second.pk, second_code).status_code == 200
        response = confirm(shop, first.pk, first_code)
    assert response.status_code != 200
    assert confirmed_rows().count() == 1


def test_day_of_an_account_is_checked_at_confirmation_not_at_request():
    """Scan la veille de la confirmation : deux jours différents, deux passages."""
    client = UserFactory(phone=PHONE, verified=True)
    shop = make_shop()
    with freeze_time("2026-12-28T12:00:00Z"):
        assert scan(client, token_of(shop)).status_code == 201
        _, created, code = pending(shop)
    with freeze_time("2026-12-29T00:10:00Z"):
        response = confirm(shop, created.pk, code)
    assert response.status_code == 200, response.content
    assert confirmed_rows().count() == 2


def test_simultaneous_services_share_one_hash_per_person():
    client = UserFactory(phone=PHONE, verified=True)
    services.confirm_by_qr(client, token_of(make_shop()))
    assert model().objects.get().client_phone_hash == client.phone_hash
