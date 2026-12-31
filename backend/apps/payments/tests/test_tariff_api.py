"""Prix des boosts affichés avant la commande (BE-065, dette de BE-045)."""

from datetime import timedelta

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.accounts.tests.factories import ProUserFactory, UserFactory
from apps.payments import tariff_services
from apps.referentials.tests.factories import CommuneFactory

from .factories import TariffFactory

pytestmark = pytest.mark.django_db

URL = "/api/v1/payments/tariffs/"


@pytest.fixture
def pro(api_client):
    api_client.force_authenticate(ProUserFactory(verified=True))
    return api_client


def read(client, commune):
    return client.get(URL, {"commune": commune.code})


def test_the_prices_in_force_for_a_commune(pro):
    zone, elsewhere = CommuneFactory(), CommuneFactory()
    TariffFactory(duration_days=30, amount=9_000)
    TariffFactory(duration_days=7, amount=1_000)
    TariffFactory(duration_days=7, amount=4_000, commune=zone)
    TariffFactory(duration_days=14, amount=5_000, commune=elsewhere)
    TariffFactory(duration_days=30, amount=1, effective_from=timezone.now() + timedelta(days=1))
    withdrawn = TariffFactory(duration_days=3, amount=500)
    tariff_services.withdraw_tariff(withdrawn.pk)

    response = read(pro, zone)

    assert response.status_code == 200, response.json()
    assert response.json() == {
        "results": [
            {"duration_days": 7, "commune": zone.code, "amount": 4_000, "currency": "GNF"},
            {"duration_days": 30, "commune": None, "amount": 9_000, "currency": "GNF"},
        ]
    }


def test_nothing_is_listed_without_a_tariff(pro):
    assert read(pro, CommuneFactory()).json() == {"results": []}


@pytest.mark.parametrize("params", [{}, {"commune": "nulle-part"}])
def test_the_commune_is_required_and_known(pro, params):
    response = pro.get(URL, params)

    assert (response.status_code, response.json()["code"]) == (400, "validation_error")


def test_only_a_professional_reads_the_prices(api_client):
    zone = CommuneFactory()
    assert read(api_client, zone).status_code == 401

    api_client.force_authenticate(UserFactory(verified=True))
    response = read(api_client, zone)

    assert (response.status_code, response.json()["code"]) == (403, "not_professional")


def test_the_queries_do_not_grow_with_the_prices(pro):
    zone = CommuneFactory()
    TariffFactory()
    with CaptureQueriesContext(connection) as one:
        read(pro, zone)
    for days in (14, 30, 60):
        TariffFactory(duration_days=days, commune=zone)

    with CaptureQueriesContext(connection) as four:
        assert len(read(pro, zone).json()["results"]) == 4

    assert len(four) == len(one)
