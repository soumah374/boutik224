"""BE-021-e : la purge des médias d'un compte supprimé est reprise tant qu'elle n'a pas abouti."""

import logging
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.services import anonymize_account
from apps.core.backlog_metrics import backlog_values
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


def test_failing_media_do_not_starve_the_others(gone, settings):
    settings.MEDIA_CLEANUP_BATCH_SIZE = 2
    _, media = gone
    first = list(Media.objects.order_by("updated_at", "pk")[:2])
    with StorageProbe({f"media/{item.pk}/" for item in first}):
        resume_account_purges()
        resume_account_purges()

    assert Media.objects.filter(purged_at__isnull=False).count() == 1
    assert len(media) == 3


def test_the_resume_is_scheduled(settings):
    entry = settings.CELERY_BEAT_SCHEDULE["listings-account-purge-resume"]
    assert entry["task"] == resume_account_purges.name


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
