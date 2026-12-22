"""Traitement d'image : aucune métadonnée dans les fichiers produits, quel que soit le format."""

import io

import pytest
from PIL import Image

from apps.listings import imaging

ICC = b"\x00" * 128 + b"fake-icc-profile-payload"
XMP = b"<x:xmpmeta xmlns:x='adobe:ns:meta/'>secret-gps</x:xmpmeta>"


def source(fmt: str, mode: str = "RGB") -> bytes:
    image = Image.new(mode, (300, 200), "red")
    exif = Image.Exif()
    exif[0x010F] = "CameraMaker"
    exif[0x8825] = {1: "N", 2: (9.0, 30.0, 0.0), 3: "W", 4: (13.0, 42.0, 0.0)}
    buffer = io.BytesIO()
    if fmt == "JPEG":
        image.save(buffer, "JPEG", exif=exif, icc_profile=ICC, comment=b"secret-comment")
    elif fmt == "PNG":
        image.save(buffer, "PNG", exif=exif, icc_profile=ICC)
    else:
        image.save(buffer, "WEBP", exif=exif, icc_profile=ICC, xmp=XMP)
    return buffer.getvalue()


@pytest.mark.parametrize("fmt", ["JPEG", "PNG", "WEBP"])
def test_no_metadata_survives_in_any_variant(fmt):
    raw = source(fmt)
    assert b"CameraMaker" in raw or fmt == "PNG"  # la source en contient bien
    result = imaging.process(raw)
    assert set(result.variants) == {200, 600, 1200}
    for data in result.variants.values():
        for needle in (
            b"CameraMaker",
            b"secret-comment",
            b"secret-gps",
            b"fake-icc",
            b"EXIF",
            b"ICCP",
        ):
            assert needle not in data
        image = Image.open(io.BytesIO(data))
        assert not image.getexif()
        assert "icc_profile" not in image.info


def test_encoder_ignores_metadata_present_in_the_image_info():
    """Défense en profondeur : même si Pillow conservait des métadonnées dans `info`."""
    image = Image.new("RGB", (100, 100), "blue")
    image.info = {"exif": b"Exif\x00\x00CameraMaker", "icc_profile": ICC, "xmp": XMP}
    data = imaging._encode(image, 200)
    assert b"CameraMaker" not in data
    assert b"fake-icc" not in data
    assert b"secret-gps" not in data


def test_process_discards_metadata_found_in_the_oriented_image_info(monkeypatch):
    original = imaging.ImageOps.exif_transpose

    def with_info(image):
        out = original(image)
        out.info["icc_profile"] = ICC
        out.info["xmp"] = XMP
        return out

    monkeypatch.setattr(imaging.ImageOps, "exif_transpose", with_info)
    result = imaging.process(source("JPEG"))
    for data in result.variants.values():
        assert b"fake-icc" not in data
        assert b"secret-gps" not in data


def test_cmyk_jpeg_is_converted_to_rgb():
    buffer = io.BytesIO()
    Image.new("CMYK", (120, 80), (0, 0, 0, 0)).save(buffer, "JPEG")
    result = imaging.process(buffer.getvalue())
    assert Image.open(io.BytesIO(result.variants[200])).mode == "RGB"


@pytest.mark.parametrize(
    ("head", "expected"),
    [
        (b"\xff\xd8\xff\xe0" + b"0" * 12, "image/jpeg"),
        (b"\x89PNG\r\n\x1a\n" + b"0" * 8, "image/png"),
        (b"RIFF\x00\x00\x00\x00WEBPVP8 ", "image/webp"),
        (b"GIF89a" + b"0" * 10, None),
        (b"RIFF\x00\x00\x00\x00WAVEfmt ", None),
        (b"", None),
    ],
)
def test_sniff_content_type(head, expected):
    assert imaging.sniff_content_type(head) == expected
