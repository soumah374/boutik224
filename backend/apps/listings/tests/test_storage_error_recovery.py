"""n3 : un média en échec pour « storage_error » (panne ou mauvaise configuration) est repris."""

from datetime import timedelta
from io import StringIO
from unittest import mock

import pytest
from botocore.exceptions import ClientError
from django.core.management import call_command
from django.utils import timezone
from freezegun import freeze_time

from apps.core.models import OutboxEvent
from apps.listings import services, storage
from apps.listings.models import Media
from apps.listings.tasks import process_media
from apps.listings.tests.helpers import make_image_bytes, make_user

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("s3")]


def failed_media(reason="storage_error", *, body: bytes | None = None, key="uploads/u/o") -> Media:
    media = Media.objects.create(
        owner=make_user() if not Media.objects.exists() else Media.objects.first().owner,
        content_type="image/jpeg",
        declared_size=10,
        original_key=key,
        status=Media.Status.FAILED,
        failure_reason=reason,
    )
    if body is not None:
        storage.get_storage().put(key, body, content_type="image/jpeg")
    return media


def denied(*_args, **_kwargs):
    raise ClientError(
        {"Error": {"Code": "AccessDenied"}, "ResponseMetadata": {"HTTPStatusCode": 403}},
        "GetObject",
    )


def test_a_storage_error_failure_keeps_the_original_for_a_later_retry():
    media = Media.objects.create(
        owner=make_user(),
        content_type="image/jpeg",
        declared_size=10,
        original_key="uploads/u/keep",
        status=Media.Status.UPLOADED,
    )
    store = storage.get_storage()
    store.put(media.original_key, make_image_bytes(), content_type="image/jpeg")
    with mock.patch.object(type(store), "get", denied):
        process_media.apply(args=[str(media.pk)])
    media.refresh_from_db()
    assert (media.status, media.failure_reason) == (Media.Status.FAILED, "storage_error")
    assert store.head(media.original_key) is not None  # la règle de cycle de vie le purgera


def test_other_refusals_still_delete_the_original():
    media = Media.objects.create(
        owner=make_user(),
        content_type="image/jpeg",
        declared_size=10,
        original_key="uploads/u/bad",
        status=Media.Status.UPLOADED,
    )
    storage.get_storage().put(media.original_key, b"not an image", content_type="image/jpeg")
    process_media(str(media.pk))
    assert storage.get_storage().head(media.original_key) is None


def test_retry_requeues_storage_error_failures():
    media = failed_media(body=make_image_bytes())
    assert services.retry_storage_failures() == 1
    media.refresh_from_db()
    assert (media.status, media.failure_reason) == (Media.Status.UPLOADED, "")
    event = OutboxEvent.objects.get(event_type="media.uploaded")
    assert event.payload == {"media_id": str(media.pk)}


def test_a_retried_media_is_then_processed_normally():
    media = failed_media(body=make_image_bytes("JPEG", (1600, 1200)))
    services.retry_storage_failures()
    process_media(str(media.pk))
    media.refresh_from_db()
    assert media.status == Media.Status.READY
    assert storage.get_storage().head(f"masters/{media.pk}.webp") is not None


def test_retry_is_idempotent():
    failed_media(body=make_image_bytes())
    assert services.retry_storage_failures() == 1
    assert services.retry_storage_failures() == 0
    assert OutboxEvent.objects.filter(event_type="media.uploaded").count() == 1


@pytest.mark.parametrize("reason", ["invalid_image", "file_too_large", "upload_missing", ""])
def test_other_failures_are_never_retried(reason):
    media = failed_media(reason, body=make_image_bytes())
    assert services.retry_storage_failures() == 0
    media.refresh_from_db()
    assert media.status == Media.Status.FAILED


@pytest.mark.parametrize("status", ["pending", "uploaded", "ready", "deleted"])
def test_only_failed_media_are_retried(status):
    media = failed_media(body=make_image_bytes())
    Media.objects.filter(pk=media.pk).update(status=status)
    assert services.retry_storage_failures() == 0


def test_media_older_than_the_lifecycle_window_are_left_alone(settings):
    settings.MEDIA_RETRY_WINDOW_HOURS = 20
    with freeze_time(timezone.now() - timedelta(hours=21)):
        old = failed_media(body=make_image_bytes(), key="uploads/u/old")
    recent = failed_media(body=make_image_bytes(), key="uploads/u/recent")
    assert services.retry_storage_failures() == 1
    old.refresh_from_db()
    recent.refresh_from_db()
    assert old.status == Media.Status.FAILED
    assert recent.status == Media.Status.UPLOADED


def test_a_media_whose_original_is_gone_is_skipped():
    media = failed_media(body=None)
    assert services.retry_storage_failures() == 0
    media.refresh_from_db()
    assert media.status == Media.Status.FAILED


def test_the_command_reports_the_number_of_media_retried():
    failed_media(body=make_image_bytes())
    out = StringIO()
    call_command("retry_failed_media", stdout=out)
    assert "1" in out.getvalue()
    assert Media.objects.get().status == Media.Status.UPLOADED
