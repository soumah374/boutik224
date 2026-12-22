"""Reprise du worker : erreurs transitoires, échec définitif, suppression de l'original."""

from unittest import mock

import pytest
from botocore.exceptions import ClientError, EndpointConnectionError

from apps.listings import services, storage
from apps.listings.models import Media
from apps.listings.tasks import process_media
from apps.listings.tests.helpers import make_image_bytes
from apps.listings.tests.test_worker import uploaded

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("s3")]


def client_error(code: str, status: int) -> ClientError:
    return ClientError(
        {"Error": {"Code": code}, "ResponseMetadata": {"HTTPStatusCode": status}}, "GetObject"
    )


TRANSIENT = [
    EndpointConnectionError(endpoint_url="http://s3.invalid"),
    client_error("InternalError", 500),
    client_error("ServiceUnavailable", 503),
    client_error("SlowDown", 503),
    client_error("Throttling", 400),
]


@pytest.mark.parametrize("error", TRANSIENT, ids=lambda e: type(e).__name__ + str(e)[:30])
def test_transient_storage_errors_are_retried_then_succeed(error, settings):
    settings.MEDIA_PROCESS_MAX_RETRIES = 3
    media = uploaded(make_image_bytes())
    real = services.process_media
    calls = {"n": 0}

    def flaky(media_id):
        calls["n"] += 1
        if calls["n"] < 3:
            raise error
        return real(media_id)

    with mock.patch.object(services, "process_media", flaky):
        process_media.apply(args=[str(media.pk)])
    assert calls["n"] == 3
    media.refresh_from_db()
    assert media.status == Media.Status.READY


def test_retries_are_bounded_then_the_media_is_marked_failed(settings):
    settings.MEDIA_PROCESS_MAX_RETRIES = 2
    media = uploaded(make_image_bytes())
    calls = {"n": 0}

    def always_down(media_id):
        calls["n"] += 1
        raise EndpointConnectionError(endpoint_url="http://s3.invalid")

    with mock.patch.object(services, "process_media", always_down):
        process_media.apply(args=[str(media.pk)])
    assert calls["n"] == 3  # 1 essai + 2 réessais
    media.refresh_from_db()
    assert (media.status, media.failure_reason) == (Media.Status.FAILED, "storage_error")


@pytest.mark.parametrize(
    "error", [client_error("AccessDenied", 403), client_error("NoSuchBucket", 404)]
)
def test_definitive_storage_errors_are_not_retried(error):
    media = uploaded(make_image_bytes())
    calls = {"n": 0}

    def denied(media_id):
        calls["n"] += 1
        raise error

    with mock.patch.object(services, "process_media", denied):
        process_media.apply(args=[str(media.pk)])
    assert calls["n"] == 1
    media.refresh_from_db()
    assert (media.status, media.failure_reason) == (Media.Status.FAILED, "storage_error")


def test_original_deletion_failure_after_ready_is_retried_on_redelivery():
    media = uploaded(make_image_bytes(with_exif=True))
    store = storage.get_storage()
    with (
        mock.patch.object(type(store), "delete", side_effect=ConnectionError("boom")),
        pytest.raises(ConnectionError),
    ):
        process_media(str(media.pk))
    media.refresh_from_db()
    assert media.status == Media.Status.READY
    assert store.head(media.original_key) is not None  # l'original (GPS) traîne encore
    process_media(str(media.pk))  # redélivrance : nettoie
    assert store.head(media.original_key) is None


def test_failing_original_cleanup_does_not_hide_a_refusal():
    media = uploaded(b"not an image")
    store = storage.get_storage()
    with mock.patch.object(type(store), "delete", side_effect=ConnectionError("boom")):
        process_media(str(media.pk))
    media.refresh_from_db()
    assert (media.status, media.failure_reason) == (Media.Status.FAILED, "invalid_image")


def test_unexpected_errors_are_not_swallowed():
    media = uploaded(make_image_bytes())
    with (
        mock.patch.object(services, "process_media", side_effect=RuntimeError("bug")),
        pytest.raises(RuntimeError),
    ):
        process_media(str(media.pk))
    media.refresh_from_db()
    assert media.status == Media.Status.UPLOADED
