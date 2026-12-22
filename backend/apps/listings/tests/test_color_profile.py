"""H6 (décision produit) : conversion vers sRGB avant de supprimer le profil ICC."""

import io

import pytest
from PIL import Image, ImageCms

from apps.listings import imaging
from apps.listings.tests.helpers import adobe_rgb_profile, make_wide_gamut_image

SOURCE = (200, 80, 40)  # couleur écrite dans le fichier, interprétée en Adobe RGB
AS_SRGB = (228, 79, 32)  # même couleur exprimée en sRGB (référence lcms2)


def decode(data: bytes) -> Image.Image:
    image = Image.open(io.BytesIO(data))
    image.load()
    return image


def pixel(data: bytes) -> tuple[int, ...]:
    r, g, b = decode(data).convert("RGB").tobytes()[:3]
    return (r, g, b)


def close(actual: tuple[int, ...], expected: tuple[int, ...], tolerance: int = 6) -> bool:
    return all(abs(a - e) <= tolerance for a, e in zip(actual, expected, strict=True))


def test_a_wide_gamut_image_is_converted_to_srgb():
    result = imaging.process(make_wide_gamut_image())
    for data in result.variants.values():
        assert close(pixel(data), AS_SRGB), pixel(data)
        assert not close(pixel(data), SOURCE, tolerance=15)  # pas la simple suppression du profil


@pytest.mark.parametrize("fmt", ["JPEG", "PNG", "WEBP"])
def test_no_icc_profile_remains_in_any_output(fmt):
    result = imaging.process(make_wide_gamut_image(fmt))
    for data in result.variants.values():
        assert decode(data).info.get("icc_profile") is None
        assert b"ICCP" not in data
        assert close(pixel(data), AS_SRGB)


def test_an_image_without_profile_is_left_unchanged():
    image = Image.new("RGB", (64, 48), SOURCE)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    result = imaging.process(buffer.getvalue())
    assert all(close(pixel(data), SOURCE, tolerance=4) for data in result.variants.values())


def test_an_embedded_srgb_profile_changes_nothing_visible():
    srgb = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    buffer = io.BytesIO()
    Image.new("RGB", (64, 48), SOURCE).save(buffer, format="JPEG", icc_profile=srgb)
    result = imaging.process(buffer.getvalue())
    assert all(close(pixel(data), SOURCE, tolerance=6) for data in result.variants.values())


def test_alpha_is_preserved_through_the_conversion():
    image = Image.new("RGBA", (64, 48), (*SOURCE, 100))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", icc_profile=adobe_rgb_profile())
    result = imaging.process(buffer.getvalue())
    out = decode(result.variants[200]).convert("RGBA").getpixel((3, 3))
    assert out[3] == 100
    assert close(out[:3], AS_SRGB)


def test_an_unreadable_profile_is_dropped_without_failing():
    buffer = io.BytesIO()
    Image.new("RGB", (64, 48), SOURCE).save(
        buffer, format="JPEG", icc_profile=b"not an icc profile"
    )
    result = imaging.process(buffer.getvalue())
    for data in result.variants.values():
        assert decode(data).info.get("icc_profile") is None
        assert close(pixel(data), SOURCE, tolerance=6)
