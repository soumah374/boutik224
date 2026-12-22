"""Traitement d'image : contrôle, correction d'orientation, miniatures WebP sans métadonnées."""

from __future__ import annotations

import io
from dataclasses import dataclass

from django.conf import settings
from PIL import Image, ImageCms, ImageOps, UnidentifiedImageError

from .models import VARIANT_WIDTHS

ALLOWED_CONTENT_TYPES = ("image/jpeg", "image/png", "image/webp")
_FORMAT_TO_TYPE = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
WEBP_QUALITY = 80


class ImageRejectedError(Exception):
    """Image refusée ; `reason` est le code stocké dans `Media.failure_reason`."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class ProcessedImage:
    width: int
    height: int
    variants: dict[int, bytes]


def sniff_content_type(head: bytes) -> str | None:
    """Type réel d'après les premiers octets (le type déclaré par le client n'est pas fiable)."""
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    return None


def _open(data: bytes) -> Image.Image:
    try:
        image = Image.open(io.BytesIO(data))
        if image.format not in _FORMAT_TO_TYPE:
            raise ImageRejectedError("invalid_image")
        if image.width * image.height > int(settings.MEDIA_MAX_PIXELS):
            raise ImageRejectedError("image_too_large")
        image.load()
    except Image.DecompressionBombError as error:
        raise ImageRejectedError("image_too_large") from error
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError) as error:
        raise ImageRejectedError("invalid_image") from error
    return image


_SRGB = ImageCms.createProfile("sRGB")


def _to_srgb(image: Image.Image, icc_profile: bytes | None) -> Image.Image:
    """Convertit vers sRGB si l'image porte un profil RGB lisible (Display-P3, Adobe RGB...).

    Sans profil, ou avec un profil illisible ou non RGB, l'image est supposée déjà en sRGB.
    """
    if not icc_profile or image.mode not in ("RGB", "RGBA"):
        return image
    try:
        source = ImageCms.ImageCmsProfile(io.BytesIO(icc_profile))
        if source.profile.xcolor_space != "RGB ":
            return image
        converted = ImageCms.profileToProfile(
            image,
            source,
            _SRGB,
            renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC,
            outputMode=image.mode,
        )
    except (ImageCms.PyCMSError, OSError, ValueError):
        return image
    return converted if converted is not None else image


def _encode(image: Image.Image, width: int) -> bytes:
    resized = image.copy()
    resized.thumbnail((width, 10 * max(image.size)), Image.Resampling.LANCZOS)
    resized.info = {}  # ni EXIF, ni XMP, ni profil ICC dans le fichier produit
    buffer = io.BytesIO()
    resized.save(buffer, format="WEBP", quality=WEBP_QUALITY, method=4)
    return buffer.getvalue()


def process(data: bytes) -> ProcessedImage:
    """Décode, applique l'orientation EXIF puis encode les trois tailles sans métadonnées."""
    image = _open(data)
    icc_profile = image.info.get("icc_profile")
    oriented = ImageOps.exif_transpose(image)
    if oriented.mode not in ("RGB", "RGBA"):
        oriented = oriented.convert("RGBA" if "A" in oriented.getbands() else "RGB")
    oriented = _to_srgb(oriented, icc_profile)
    oriented.info = {}
    return ProcessedImage(
        width=oriented.width,
        height=oriented.height,
        variants={width: _encode(oriented, width) for width in VARIANT_WIDTHS},
    )
