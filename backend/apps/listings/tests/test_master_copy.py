"""H5 (décision produit) : copie maîtresse privée nettoyée et régénération des miniatures."""

import importlib
import io
from unittest import mock

import pytest
from django.core.management import CommandError, call_command
from PIL import Image

from apps.accounts.models import User
from apps.core.events import clear_handlers, handlers_for
from apps.listings import events, services, storage
from apps.listings.models import Media
from apps.listings.tasks import process_media
from apps.listings.tests.helpers import make_image_bytes, make_user, make_wide_gamut_image

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("s3")]


def master_key(media: Media) -> str:
    return f"masters/{media.pk}.webp"


def variant_key(media: Media, width: int) -> str:
    return f"media/{media.pk}/{width}.webp"


def exists(key: str) -> bool:
    return storage.get_storage().head(key) is not None


def read(key: str) -> bytes:
    assert exists(key), f"objet absent : {key}"
    return storage.get_storage().get(key, max_bytes=20_000_000)


def decode(data: bytes) -> Image.Image:
    image = Image.open(io.BytesIO(data))
    image.load()
    return image


def owner():
    return User.objects.first() or make_user()


def ready(body: bytes) -> Media:
    media = Media.objects.create(
        owner=owner(),
        content_type="image/jpeg",
        declared_size=len(body),
        original_key="uploads/u/orig",
        status=Media.Status.UPLOADED,
    )
    storage.get_storage().put(media.original_key, body, content_type="image/jpeg")
    process_media(str(media.pk))
    media.refresh_from_db()
    assert media.status == Media.Status.READY
    return media


# --- copie maîtresse -------------------------------------------------------------------------


def test_a_private_master_copy_is_stored_when_the_media_becomes_ready():
    media = ready(make_image_bytes("JPEG", (1600, 1200)))
    key = master_key(media)
    head = storage.get_storage().head(key)
    assert head is not None
    assert head.content_type == "image/webp"
    assert not key.startswith("media/")  # préfixe lisible anonymement : jamais la maîtresse
    assert decode(read(key)).size == (1600, 1200)


def test_the_master_is_capped_at_2048_pixels_and_never_upscaled():
    large = ready(make_image_bytes("JPEG", (3000, 2000)))
    assert decode(read(master_key(large))).size == (2048, 1365)
    assert (large.width, large.height) == (3000, 2000)  # dimensions d'origine conservées
    small = ready(make_image_bytes("JPEG", (800, 600)))
    assert decode(read(master_key(small))).size == (800, 600)


def test_the_master_contains_no_metadata_and_is_srgb():
    media = ready(make_wide_gamut_image("JPEG", (400, 300)))
    raw = read(master_key(media))
    image = decode(raw)
    assert image.format == "WEBP"
    assert image.info.get("icc_profile") is None
    assert not image.getexif()
    for marker in (b"ICCP", b"EXIF", b"XMP"):
        assert marker not in raw
    red = image.convert("RGB").getpixel((3, 3))
    assert isinstance(red, tuple)
    assert red[0] > 215  # (200, 80, 40) Adobe RGB -> environ (228, 79, 32) en sRGB


def test_the_master_has_the_exif_orientation_applied_and_no_gps():
    source = Image.new("RGB", (1000, 400), (10, 20, 30))
    exif = Image.Exif()
    exif[0x0112] = 6
    exif[0x8825] = {1: "N", 2: (9.0, 30.0, 0.0), 3: "W", 4: (13.0, 42.0, 0.0)}
    buffer = io.BytesIO()
    source.save(buffer, format="JPEG", exif=exif)
    media = ready(buffer.getvalue())
    raw = read(master_key(media))
    assert decode(raw).size == (400, 1000)
    assert b"EXIF" not in raw


def test_the_original_is_still_deleted_and_a_failed_media_has_no_master():
    media = ready(make_image_bytes(with_exif=True))
    assert not exists(media.original_key)
    bad = Media.objects.create(
        owner=media.owner,
        content_type="image/jpeg",
        declared_size=3,
        original_key="uploads/u/bad",
        status=Media.Status.UPLOADED,
    )
    storage.get_storage().put(bad.original_key, b"not an image", content_type="image/jpeg")
    process_media(str(bad.pk))
    assert not exists(master_key(bad))


def test_the_media_is_not_ready_until_the_master_is_stored():
    media = Media.objects.create(
        owner=make_user(),
        content_type="image/jpeg",
        declared_size=5,
        original_key="uploads/u/o",
        status=Media.Status.UPLOADED,
    )
    store = storage.get_storage()
    store.put(media.original_key, make_image_bytes(), content_type="image/jpeg")
    real_put = type(store).put

    def fail_on_master(self, key, data, *, content_type):
        if key.startswith("masters/"):
            raise ConnectionError("boom")
        return real_put(self, key, data, content_type=content_type)

    with mock.patch.object(type(store), "put", fail_on_master), pytest.raises(ConnectionError):
        process_media(str(media.pk))
    media.refresh_from_db()
    assert media.status == Media.Status.UPLOADED
    assert exists(media.original_key)  # reprise possible


def test_purging_a_user_deletes_the_master_copy():
    media = ready(make_image_bytes())
    assert exists(master_key(media))
    services.purge_user_media(media.owner_id)
    assert not exists(master_key(media))
    services.purge_user_media(media.owner_id)  # rejouable


def test_a_worker_finishing_after_the_purge_removes_the_master_too():
    media = Media.objects.create(
        owner=make_user(),
        content_type="image/jpeg",
        declared_size=5,
        original_key="uploads/u/race",
        status=Media.Status.UPLOADED,
    )
    store = storage.get_storage()
    store.put(media.original_key, make_image_bytes(), content_type="image/jpeg")
    real_put = type(store).put
    state = {"purged": False}

    def put_then_purge(self, key, data, *, content_type):
        real_put(self, key, data, content_type=content_type)
        if not state["purged"]:
            state["purged"] = True
            clear_handlers()
            importlib.reload(events)
            for handler in handlers_for("account.anonymized"):
                handler("evt", {"user_id": media.owner_id})

    with mock.patch.object(type(store), "put", put_then_purge):
        process_media(str(media.pk))
    media.refresh_from_db()
    assert media.status == "deleted"
    assert not exists(master_key(media))
    assert not exists(variant_key(media, 200))


# --- régénération des miniatures -------------------------------------------------------------


def test_variants_are_regenerated_from_the_master():
    media = ready(make_image_bytes("JPEG", (1600, 1200)))
    for width in (200, 600, 1200):
        storage.get_storage().delete(variant_key(media, width))
    assert services.regenerate_variants(media.pk) is True
    for width, height in ((200, 150), (600, 450), (1200, 900)):
        assert decode(read(variant_key(media, width))).size == (width, height)


def test_new_sizes_can_be_generated_and_are_never_upscaled():
    media = ready(make_image_bytes("JPEG", (1600, 1200)))
    assert services.regenerate_variants(media.pk, widths=(400, 2000)) is True
    assert decode(read(variant_key(media, 400))).size == (400, 300)
    assert decode(read(variant_key(media, 2000))).size == (1600, 1200)  # jamais agrandie


def test_regeneration_is_idempotent():
    media = ready(make_image_bytes("JPEG", (1600, 1200)))
    assert services.regenerate_variants(media.pk) is True
    first = {w: read(variant_key(media, w)) for w in (200, 600, 1200)}
    assert services.regenerate_variants(media.pk) is True
    assert {w: read(variant_key(media, w)) for w in (200, 600, 1200)} == first
    media.refresh_from_db()
    assert media.status == Media.Status.READY


@pytest.mark.parametrize("status", ["pending", "uploaded", "failed", "deleted"])
def test_only_ready_media_are_regenerated(status):
    media = Media.objects.create(
        owner=make_user(), content_type="image/jpeg", declared_size=5, status=status
    )
    store = storage.get_storage()
    with mock.patch.object(type(store), "put") as put:
        assert services.regenerate_variants(media.pk) is False
    put.assert_not_called()


@pytest.mark.parametrize("status", ["pending", "uploaded", "failed", "deleted"])
def test_a_not_ready_media_is_never_regenerated_even_with_a_master_copy(status):
    """m2 : le filtre de statut doit tenir seul, même si une copie maîtresse existe."""
    media = Media.objects.create(
        owner=owner(),
        content_type="image/jpeg",
        declared_size=5,
        original_key="uploads/u/orig",
        status=status,
    )
    storage.get_storage().put(
        master_key(media), make_image_bytes("WEBP", (800, 600)), content_type="image/webp"
    )
    store = storage.get_storage()
    with mock.patch.object(type(store), "put") as put:
        assert services.regenerate_variants(media.pk) is False
    put.assert_not_called()  # rien n'est écrit pour un média non prêt
    assert exists(master_key(media))  # et la copie maîtresse n'est pas touchée


def test_a_media_without_master_is_skipped_without_error():
    media = ready(make_image_bytes())
    storage.get_storage().delete(master_key(media))
    assert services.regenerate_variants(media.pk) is False


def test_unknown_media_is_ignored():
    assert services.regenerate_variants("00000000-0000-0000-0000-000000000000") is False


@pytest.mark.parametrize("widths", [(0,), (-5,), (8,), (5000,)])
def test_unreasonable_widths_are_refused(widths):
    media = ready(make_image_bytes())
    with pytest.raises(ValueError, match="width"):
        services.regenerate_variants(media.pk, widths=widths)


def test_a_media_deleted_during_regeneration_leaves_no_new_object():
    media = ready(make_image_bytes("JPEG", (1600, 1200)))
    store = storage.get_storage()
    real_put = type(store).put

    def put_then_purge(self, key, data, *, content_type):
        real_put(self, key, data, content_type=content_type)
        Media.objects.filter(pk=media.pk).update(status=Media.Status.DELETED)

    with mock.patch.object(type(store), "put", put_then_purge):
        assert services.regenerate_variants(media.pk, widths=(400,)) is False
    assert not exists(variant_key(media, 400))


def test_the_management_command_regenerates_every_ready_media(capsys):
    first = ready(make_image_bytes("JPEG", (1600, 1200)))
    second = ready(make_image_bytes("PNG", (900, 900)))
    for media in (first, second):
        storage.get_storage().delete(variant_key(media, 200))
    call_command("regenerate_media_variants")
    assert "2" in capsys.readouterr().out
    assert exists(variant_key(first, 200))
    assert exists(variant_key(second, 200))


def test_the_management_command_accepts_widths_and_a_single_media(capsys):
    target, other = ready(make_image_bytes()), ready(make_image_bytes())
    call_command("regenerate_media_variants", "--media-id", str(target.pk), "--width", "400")
    assert exists(variant_key(target, 400))
    assert not exists(variant_key(other, 400))


def test_the_command_refuses_a_malformed_media_id():
    with pytest.raises(CommandError, match="UUID"):
        call_command("regenerate_media_variants", "--media-id", "nope")


def test_purging_a_user_also_deletes_the_extra_sizes_generated_later():
    media = ready(make_image_bytes("JPEG", (1600, 1200)))
    assert services.regenerate_variants(media.pk, widths=(400, 800)) is True
    services.purge_user_media(media.owner_id)
    for width in (200, 400, 600, 800, 1200):
        assert not exists(variant_key(media, width))
    assert not exists(master_key(media))
