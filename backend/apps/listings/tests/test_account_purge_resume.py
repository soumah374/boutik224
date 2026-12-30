"""BE-021-e : la purge des médias d'un compte supprimé est reprise tant qu'elle n'a pas abouti."""

import logging
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.services import anonymize_account
from apps.core.backlog_metrics import backlog_values
from apps.listings import cleanup_services, services
from apps.listings.models import Media
from apps.listings.tasks import resume_account_purges
from apps.shops.tests.factories import ActiveShopFactory

from .test_purge_isolation import StorageProbe, keys_of, listed, media_with_objects

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("s3")]


@pytest.fixture
def gone():
    """Compte supprimé dont la purge a été abandonnée (stockage en panne)."""
    owner = ActiveShopFactory().owner
    media = [media_with_objects(owner, age) for age in (30, 20, 10)]
    anonymize_account(owner)
    return owner, media


def purged(media) -> bool:
    media.refresh_from_db()
    return media.purged_at is not None and not keys_of(media) & listed()


def test_an_abandoned_purge_is_resumed(gone):
    _, media = gone
    resume_account_purges()
    assert all(purged(item) for item in media)

    with StorageProbe(set()) as probe:
        resume_account_purges()
    assert probe.prefixes == []


@pytest.mark.parametrize("change", [{}, {"is_active": False}])
def test_a_living_account_is_never_touched(change):
    media = media_with_objects(ActiveShopFactory().owner, 60 * 24 * 90)
    Media.objects.filter(pk=media.pk).update(status="deleted")
    User.objects.filter(pk=media.owner_id).update(**change or {"language": "fr"})

    resume_account_purges()

    assert keys_of(media) <= listed()


def test_a_failure_does_not_stop_the_others(gone, caplog):
    _, media = gone
    with StorageProbe({f"media/{media[0].pk}/"}), caplog.at_level(logging.INFO, "apps.listings"):
        resume_account_purges()

    assert [purged(item) for item in media] == [False, True, True]
    assert "account_media_purge purged=2 failed=1" in caplog.text
    assert str(media[0].pk) not in caplog.text

    resume_account_purges()
    assert purged(media[0])


def test_failing_media_do_not_starve_the_others(settings):
    """Déjà `deleted` et toujours en échec, elles passent derrière à chaque passage."""
    settings.MEDIA_CLEANUP_BATCH_SIZE = 1
    owner = ActiveShopFactory().owner
    broken, healthy = media_with_objects(owner, 20), media_with_objects(owner, 10)
    anonymize_account(owner)
    now = timezone.now()
    for item, hours in ((broken, 2), (healthy, 1)):
        Media.objects.filter(pk=item.pk).update(
            status="deleted", updated_at=now - timedelta(hours=hours)
        )

    with StorageProbe({f"media/{broken.pk}/"}):
        resume_account_purges()
        resume_account_purges()

    assert purged(healthy)


def test_a_living_account_is_refused_even_when_asked_directly():
    media = media_with_objects(ActiveShopFactory().owner, 0)
    assert services.purge_account_media(media.pk) is False
    assert keys_of(media) <= listed()


def test_a_slow_storage_does_not_hold_the_worker(gone, settings, monkeypatch, caplog):
    _, media = gone
    clock = iter([0, 1, settings.MEDIA_CLEANUP_MAX_SECONDS + 1])
    monkeypatch.setattr(cleanup_services, "monotonic", lambda: next(clock))
    with caplog.at_level(logging.INFO, "apps.listings"):
        resume_account_purges()

    assert sum(purged(item) for item in media) == 1
    assert "interrupted=True" in caplog.text


def test_the_resume_is_scheduled_every_hour(settings):
    entry = settings.CELERY_BEAT_SCHEDULE["listings-account-purge-resume"]
    assert entry["task"] == resume_account_purges.name
    schedule = entry["schedule"]
    assert (len(schedule.hour), len(schedule.minute)) == (24, 1)
    assert len(schedule.day_of_month) == 31


def test_the_metrics_count_what_is_left_and_its_age(gone):
    owner, _ = gone
    media_with_objects(ActiveShopFactory().owner, 60)  # compte vivant : ne compte pas
    User.objects.filter(pk=owner.pk).update(anonymized_at=timezone.now() - timedelta(hours=30))

    values = backlog_values()
    assert values["boutik_account_media_unpurged"] == 3
    assert values["boutik_account_media_unpurged_age_seconds"] == pytest.approx(108_000, abs=60)

    resume_account_purges()
    values = backlog_values()
    assert values["boutik_account_media_unpurged"] == 0
    assert values["boutik_account_media_unpurged_age_seconds"] == 0
