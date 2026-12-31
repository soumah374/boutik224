"""Durées métier réglables (BE-065) : valeurs par défaut, bornes, historique daté."""

from datetime import timedelta

import pytest
from django.db import transaction
from django.utils import timezone
from freezegun import freeze_time

from apps.core import parameters
from apps.core.models import DurationChange

pytestmark = pytest.mark.django_db

DEFAULTS = {
    "listing_expiry": (60, 7, 730),
    "listing_archive": (90, 7, 730),
    "reward_validity": (60, 7, 730),
    "card_inactivity": (365, 90, 1825),
    "dispute_window": (7, 1, 90),
    "review_window": (30, 1, 365),
    "boost_activation": (30, 1, 365),
}


def write(key: str, days: int):
    with transaction.atomic():
        return parameters.set_days(key, days)


def test_every_duration_has_its_current_value_and_bounds_by_default():
    found = {
        key: (parameters.current_days(key), item.minimum, item.maximum)
        for key, item in parameters.DEFINITIONS.items()
    }

    assert found == DEFAULTS
    assert not DurationChange.objects.exists()


def test_the_environment_stays_the_default_until_a_value_is_entered(settings):
    settings.LISTING_EXPIRY_DAYS = 45
    assert parameters.current_days("listing_expiry") == 45

    write("listing_expiry", 30)

    assert parameters.current_days("listing_expiry") == 30


def test_a_value_applies_from_the_moment_it_is_entered_and_history_is_kept():
    before = timezone.now() - timedelta(seconds=1)

    assert write("reward_validity", 90) == (60, 90)
    assert write("reward_validity", 30) == (90, 30)

    schedule = parameters.schedule("reward_validity")
    assert schedule.at(before) == timedelta(days=60)
    assert schedule.at(timezone.now()) == timedelta(days=30)
    assert [row.days for row in DurationChange.objects.order_by("pk")] == [90, 30]


def test_the_value_before_the_first_change_survives_a_new_environment_default(settings):
    before = timezone.now() - timedelta(seconds=1)
    write("boost_activation", 10)

    settings.PAYMENT_BOOST_ACTIVATION_DAYS = 200

    assert parameters.schedule("boost_activation").at(before) == timedelta(days=30)


def test_entering_the_value_already_entered_writes_nothing():
    write("dispute_window", 9)

    assert write("dispute_window", 9) is None

    assert DurationChange.objects.count() == 1


def test_entering_the_default_value_freezes_it_against_the_environment(settings):
    assert write("listing_expiry", 60) == (60, 60)
    assert write("listing_expiry", 60) is None

    settings.LISTING_EXPIRY_DAYS = 10

    assert parameters.current_days("listing_expiry") == 60


@pytest.mark.parametrize(("key", "days"), [("listing_expiry", 6), ("dispute_window", 91)])
def test_a_value_out_of_bounds_is_refused(key, days):
    with pytest.raises(parameters.InvalidDurationError):
        write(key, days)

    assert not DurationChange.objects.exists()


def test_a_history_line_is_neither_changed_nor_deleted():
    write("review_window", 45)
    row = DurationChange.objects.get()
    row.days = 1

    with pytest.raises(TypeError):
        row.save()
    with pytest.raises(TypeError):
        row.delete()


def test_a_deadline_follows_the_value_in_force_when_its_right_was_born():
    with freeze_time("2027-01-01"):
        old = DurationChange.objects.create(
            key="other", days=1, previous_days=1, effective_from=timezone.now()
        )
    with freeze_time("2027-03-01"):
        write("reward_validity", 10)
    schedule = parameters.schedule("reward_validity")

    def matching(method, now):
        return DurationChange.objects.filter(pk=old.pk).filter(method("effective_from", now))

    with freeze_time("2027-03-01T23:59:59"):
        now = timezone.now()
        # Né en janvier, sous 60 jours : encore dû, malgré les 10 jours saisis depuis.
        assert matching(schedule.running, now).exists()
        assert not matching(schedule.elapsed, now).exists()
    with freeze_time("2027-03-02"):
        now = timezone.now()
        assert matching(schedule.elapsed, now).exists()
        assert not matching(schedule.running, now).exists()


def test_a_right_born_at_the_very_instant_of_a_change_follows_the_new_value():
    with freeze_time("2027-03-01T12:00:00"):
        write("reward_validity", 10)
        born = DurationChange.objects.create(
            key="other", days=1, previous_days=1, effective_from=timezone.now()
        )
    schedule = parameters.schedule("reward_validity")
    row = DurationChange.objects.filter(pk=born.pk)

    assert schedule.at(born.effective_from) == timedelta(days=10)
    with freeze_time("2027-03-11T11:59:59"):
        assert row.filter(schedule.running("effective_from", timezone.now())).exists()
    with freeze_time("2027-03-11T12:00:00"):
        assert row.filter(schedule.elapsed("effective_from", timezone.now())).exists()
        assert not row.filter(schedule.running("effective_from", timezone.now())).exists()
