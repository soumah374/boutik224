"""Worker de traitement : miniatures WebP 200/600/1200 px, sans EXIF, idempotent."""

import importlib
import io
from unittest import mock

import pytest
from PIL import Image

from apps.core.events import clear_handlers, handlers_for
from apps.listings import events, services, storage
from apps.listings.models import Media
from apps.listings.tasks import process_media
from apps.listings.tests.helpers import make_image_bytes, make_user

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("s3")]

KEYS = [f"media/{{id}}/{w}.webp" for w in (200, 600, 1200)]


def uploaded(body: bytes, content_type="image/jpeg") -> Media:
    media = Media.objects.create(
        owner=make_user(),
        content_type=content_type,
        declared_size=len(body),
        original_key="uploads/u/orig",
        status=Media.Status.UPLOADED,
    )
    storage.get_storage().put(media.original_key, body, content_type=content_type)
    return media


def variant(media: Media, width: int) -> Image.Image:
    data = storage.get_storage().get(f"media/{media.pk}/{width}.webp", max_bytes=10_000_000)
    image = Image.open(io.BytesIO(data))
    image.load()
    return image


def test_generates_three_webp_variants():
    media = uploaded(make_image_bytes("JPEG", (1600, 1200)))
    process_media(str(media.pk))
    media.refresh_from_db()
    assert media.status == Media.Status.READY
    assert (media.width, media.height) == (1600, 1200)
    for width, height in ((200, 150), (600, 450), (1200, 900)):
        image = variant(media, width)
        assert image.format == "WEBP"
        assert image.size == (width, height)
    head = storage.get_storage().head(f"media/{media.pk}/200.webp")
    assert head is not None
    assert head.content_type == "image/webp"


@pytest.mark.parametrize("fmt", ["PNG", "WEBP"])
def test_accepts_png_and_webp_sources(fmt):
    media = uploaded(make_image_bytes(fmt, (800, 800)), content_type=f"image/{fmt.lower()}")
    process_media(str(media.pk))
    media.refresh_from_db()
    assert media.status == Media.Status.READY
    assert variant(media, 600).size == (600, 600)


def test_small_images_are_not_upscaled():
    media = uploaded(make_image_bytes("JPEG", (300, 100)))
    process_media(str(media.pk))
    assert variant(media, 200).size == (200, 67)
    assert variant(media, 600).size == (300, 100)
    assert variant(media, 1200).size == (300, 100)


def test_exif_and_gps_are_removed_from_every_produced_file():
    source = make_image_bytes("JPEG", (1000, 800), with_exif=True)
    assert Image.open(io.BytesIO(source)).getexif()  # la source en contient bien
    media = uploaded(source)
    process_media(str(media.pk))
    for width in (200, 600, 1200):
        raw = storage.get_storage().get(f"media/{media.pk}/{width}.webp", max_bytes=10_000_000)
        assert b"EXIF" not in raw
        assert b"CameraMaker" not in raw
        image = Image.open(io.BytesIO(raw))
        assert not image.getexif()
        assert "exif" not in image.info
        assert "xmp" not in image.info


def test_orientation_is_applied_before_metadata_is_dropped():
    image = Image.new("RGB", (1000, 400), (10, 20, 30))
    exif = Image.Exif()
    exif[0x0112] = 6  # rotation de 90 degrés à appliquer
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", exif=exif)
    media = uploaded(buffer.getvalue())
    process_media(str(media.pk))
    media.refresh_from_db()
    assert (media.width, media.height) == (400, 1000)
    assert variant(media, 1200).size == (400, 1000)


def test_original_with_metadata_is_deleted_after_processing():
    media = uploaded(make_image_bytes(with_exif=True))
    process_media(str(media.pk))
    assert storage.get_storage().head(media.original_key) is None


def test_worker_is_idempotent():
    media = uploaded(make_image_bytes())
    process_media(str(media.pk))
    store = storage.get_storage()
    with (
        mock.patch.object(type(store), "put") as put,
        mock.patch.object(type(store), "get") as get,
    ):
        process_media(str(media.pk))
        process_media(str(media.pk))
    put.assert_not_called()
    get.assert_not_called()
    media.refresh_from_db()
    assert media.status == Media.Status.READY
    assert variant(media, 200).size == (200, 150)


def test_rerun_after_partial_failure_completes_without_duplicates():
    media = uploaded(make_image_bytes())
    store = storage.get_storage()
    real_put = type(store).put
    calls = {"n": 0}

    def flaky(self, key, data, *, content_type):
        calls["n"] += 1
        if calls["n"] == 2:
            raise ConnectionError("boom")
        return real_put(self, key, data, content_type=content_type)

    with mock.patch.object(type(store), "put", flaky), pytest.raises(ConnectionError):
        process_media(str(media.pk))
    media.refresh_from_db()
    assert media.status == Media.Status.UPLOADED  # reprise possible
    process_media(str(media.pk))
    media.refresh_from_db()
    assert media.status == Media.Status.READY
    assert variant(media, 1200).size == (1200, 900)


def test_corrupted_image_marks_the_media_failed():
    media = uploaded(b"\xff\xd8\xff" + b"garbage" * 20)
    process_media(str(media.pk))
    media.refresh_from_db()
    assert media.status == Media.Status.FAILED
    assert media.failure_reason == "invalid_image"
    assert storage.get_storage().head(media.original_key) is None


def test_decompression_bomb_is_refused(settings):
    settings.MEDIA_MAX_PIXELS = 10_000
    media = uploaded(make_image_bytes("PNG", (200, 200)), content_type="image/png")
    process_media(str(media.pk))
    media.refresh_from_db()
    assert media.status == Media.Status.FAILED
    assert media.failure_reason == "image_too_large"


def test_unknown_media_is_ignored():
    process_media("11111111-1111-1111-1111-111111111111")
    process_media("not-a-uuid")


def test_pending_media_is_not_processed():
    media = Media.objects.create(owner=make_user(), content_type="image/jpeg", declared_size=1)
    process_media(str(media.pk))
    media.refresh_from_db()
    assert media.status == Media.Status.PENDING


def test_media_uploaded_event_triggers_the_worker():
    media = uploaded(make_image_bytes())
    clear_handlers()  # d'autres tests vident le registre : on rejoue l'enregistrement
    importlib.reload(events)
    handlers = handlers_for("media.uploaded")
    assert len(handlers) == 1
    for handler in handlers:
        handler("evt-1", {"media_id": str(media.pk)})
    media.refresh_from_db()
    assert media.status == Media.Status.READY


def test_service_public_urls_are_empty_until_ready():
    media = uploaded(make_image_bytes())
    assert services.variant_urls(media) == {}


def test_object_vanished_before_processing_marks_the_media_failed():
    media = uploaded(make_image_bytes())
    storage.get_storage().delete(media.original_key)
    process_media(str(media.pk))
    media.refresh_from_db()
    assert (media.status, media.failure_reason) == (Media.Status.FAILED, "upload_missing")


def test_object_over_the_limit_at_processing_time_is_refused(settings):
    settings.MEDIA_MAX_BYTES = 100
    media = uploaded(make_image_bytes())
    process_media(str(media.pk))
    media.refresh_from_db()
    assert (media.status, media.failure_reason) == (Media.Status.FAILED, "file_too_large")


def test_non_supported_format_inside_a_valid_image_is_refused():
    media = uploaded(make_image_bytes("GIF", (50, 50)))
    process_media(str(media.pk))
    media.refresh_from_db()
    assert (media.status, media.failure_reason) == (Media.Status.FAILED, "invalid_image")


def test_palette_and_transparency_are_handled():
    image = Image.new("P", (400, 300))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", transparency=0)
    media = uploaded(buffer.getvalue(), content_type="image/png")
    process_media(str(media.pk))
    media.refresh_from_db()
    assert media.status == Media.Status.READY
    assert variant(media, 200).mode in ("RGB", "RGBA")


def test_mismatching_declared_type_is_refused_at_completion():
    from apps.listings.tests.helpers import client_for, media_url

    media = uploaded(make_image_bytes("PNG", (50, 50)), content_type="image/jpeg")
    Media.objects.filter(pk=media.pk).update(status=Media.Status.PENDING)
    response = client_for(media.owner).post(media_url(media.pk, "complete/"))
    assert response.status_code == 422


def test_a_ready_media_is_never_downgraded_by_a_concurrent_worker():
    """Redélivrance concurrente : le worker B lit l'original pendant que A termine."""
    media = uploaded(make_image_bytes())
    store = storage.get_storage()
    real_get = type(store).get
    state = {"first": True}

    def get_after_other_worker_finished(self, key, *, max_bytes):
        if state["first"]:
            state["first"] = False
            process_media(str(media.pk))  # le worker A termine : READY, original supprimé
            raise storage.ObjectNotFoundError(key)  # le worker B ne retrouve plus l'original
        return real_get(self, key, max_bytes=max_bytes)

    with mock.patch.object(type(store), "get", get_after_other_worker_finished):
        process_media(str(media.pk))  # worker B
    media.refresh_from_db()
    assert media.status == Media.Status.READY
    assert media.failure_reason == ""
    assert storage.get_storage().head(f"media/{media.pk}/200.webp") is not None


def test_a_final_state_is_never_overwritten_by_a_stale_failure():
    media = uploaded(b"not an image")
    stale = Media.objects.get(pk=media.pk)  # copie périmée (« uploaded ») d'un autre worker
    process_media(str(media.pk))
    Media.objects.filter(pk=media.pk).update(status=Media.Status.READY, failure_reason="")
    services._fail(stale, "invalid_image")
    media.refresh_from_db()
    assert (media.status, media.failure_reason) == (Media.Status.READY, "")


def test_default_pixel_ceiling_bounds_worker_memory(settings):
    assert settings.MEDIA_MAX_PIXELS <= 25_000_000


def test_images_above_the_default_ceiling_are_refused_before_decoding():
    media = uploaded(make_image_bytes("PNG", (5001, 5001), mode="L"), content_type="image/png")
    process_media(str(media.pk))
    media.refresh_from_db()
    assert (media.status, media.failure_reason) == (Media.Status.FAILED, "image_too_large")
