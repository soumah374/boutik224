"""Tarifs : date d'effet, historique, un seul tarif en vigueur, aucun tarif chargé."""

from datetime import timedelta

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.payments import selectors
from apps.payments.models import Tariff
from apps.referentials.tests.factories import CommuneFactory

from .factories import TariffFactory

pytestmark = pytest.mark.django_db


def _in_force(commune_id=None, duration=7, at=None):
    return selectors.tariff_in_force(
        "listing_boost", duration_days=duration, commune_id=commune_id, at=at or timezone.now()
    )


def test_no_tariff_is_loaded_by_migrations():
    assert not Tariff.objects.exists()
    assert _in_force() is None


def test_the_latest_effective_tariff_applies_and_history_is_kept():
    now = timezone.now()
    old = TariffFactory(amount=1_000, effective_from=now - timedelta(days=10))
    TariffFactory(amount=2_000, effective_from=now - timedelta(days=1))
    TariffFactory(amount=3_000, effective_from=now + timedelta(days=1))

    assert _in_force().amount == 2_000
    assert _in_force(at=now - timedelta(days=5)) == old
    assert Tariff.objects.count() == 3


def test_a_commune_tariff_wins_over_the_general_one():
    commune, other = CommuneFactory(), CommuneFactory()
    TariffFactory(amount=5_000, commune=commune, effective_from=timezone.now() - timedelta(days=9))
    TariffFactory(amount=1_000)

    assert _in_force(commune.pk).amount == 5_000
    assert _in_force(other.pk).amount == 1_000


def test_duration_must_match():
    TariffFactory(duration_days=30)

    assert _in_force(duration=7) is None


@pytest.mark.parametrize("with_commune", [False, True])
def test_two_tariffs_cannot_start_at_the_same_instant(with_commune):
    commune = CommuneFactory() if with_commune else None
    first = TariffFactory(commune=commune)

    with pytest.raises(IntegrityError), transaction.atomic():
        TariffFactory(commune=commune, effective_from=first.effective_from, amount=9_000)


def test_a_tariff_is_a_positive_amount():
    with pytest.raises(IntegrityError), transaction.atomic():
        TariffFactory(amount=0)
