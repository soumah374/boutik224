"""Traitement d'image : contrôle, correction d'orientation, miniatures WebP sans métadonnées."""

from __future__ import annotations

import io
import math
from collections.abc import Sequence
from dataclasses import dataclass

from django.conf import settings
from PIL import Image, ImageCms, ImageOps, UnidentifiedImageError

from .models import VARIANT_WIDTHS

ALLOWED_CONTENT_TYPES = ("image/jpeg", "image/png", "image/webp")
_FORMAT_TO_TYPE = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
WEBP_QUALITY = 80
MASTER_QUALITY = 90
MASTER_MAX_SIDE = 2048  # copie maîtresse : plus grand côté, jamais agrandie
MIN_WIDTH, MAX_WIDTH = 16, MASTER_MAX_SIDE  # largeurs de miniatures acceptées à la régénération


class ImageRejectedError(Exception):
    """Image refusée ; `reason` est le code stocké dans `Media.failure_reason`."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class ProcessedImage:
    width: int
    height: int
    master: bytes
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


def _webp(image: Image.Image, *, quality: int) -> bytes:
    image.info = {}  # ni EXIF, ni XMP, ni profil ICC dans le fichier produit
    buffer = io.BytesIO()
    image.save(buffer, format="WEBP", quality=quality, method=4)
    return buffer.getvalue()


def _fit(size: tuple[int, int], box: tuple[int, int]) -> tuple[int, int]:
    """Dimensions obtenues par `Image.thumbnail` (ratio conservé, jamais d'agrandissement)."""
    width, height = size
    x, y = box
    if x >= width and y >= height:
        return width, height
    aspect = width / height
    if x / y >= aspect:
        number = y * aspect
        x = max(min(math.floor(number), math.ceil(number), key=lambda n: abs(aspect - n / y)), 1)
    else:
        number = x / aspect
        y = max(
            min(
                math.floor(number),
                math.ceil(number),
                key=lambda n: 0 if n == 0 else abs(aspect - x / n),
            ),
            1,
        )
    return x, y


def _variant_box(size: tuple[int, int], width: int) -> tuple[int, int]:
    return width, 10 * max(size)


def variant_size(width: int, height: int, variant_width: int) -> tuple[int, int]:
    """Taille de la miniature produite pour une image de `width` x `height`, sans la relire."""
    master = _fit((width, height), (MASTER_MAX_SIDE, MASTER_MAX_SIDE))
    return _fit(master, _variant_box(master, variant_width))


def _encode(image: Image.Image, width: int) -> bytes:
    resized = image.copy()
    resized.thumbnail(_variant_box(image.size, width), Image.Resampling.LANCZOS)
    return _webp(resized, quality=WEBP_QUALITY)


def process(data: bytes) -> ProcessedImage:
    """Décode, oriente, produit la copie maîtresse (sRGB, <= 2048 px) puis les miniatures.

    Le profil couleur est converti sur la copie maîtresse déjà réduite (au plus ~4 Mpx) et non
    sur l'image d'origine (jusqu'à 25 Mpx) : le coût mémoire et temps reste borné. Les miniatures
    sont dérivées de cette copie ; aucune sortie ne contient de métadonnées.
    """
    image = _open(data)
    icc_profile = image.info.get("icc_profile")
    master = ImageOps.exif_transpose(image)
    if master.mode not in ("RGB", "RGBA"):
        master = master.convert("RGBA" if "A" in master.getbands() else "RGB")
    width, height = master.size
    master.thumbnail((MASTER_MAX_SIDE, MASTER_MAX_SIDE), Image.Resampling.LANCZOS)
    master = _to_srgb(master, icc_profile)
    return ProcessedImage(
        width=width,
        height=height,
        master=_webp(master.copy(), quality=MASTER_QUALITY),
        variants={w: _encode(master, w) for w in VARIANT_WIDTHS},
    )


def variants_from_master(master: bytes, widths: Sequence[int]) -> dict[int, bytes]:
    """Miniatures WebP (jamais agrandies) à partir de la copie maîtresse déjà nettoyée."""
    try:
        image = Image.open(io.BytesIO(master))
        if image.format != "WEBP" or max(image.size) > MASTER_MAX_SIDE:
            raise ImageRejectedError("invalid_image")
        image.load()
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError) as error:
        raise ImageRejectedError("invalid_image") from error
    return {width: _encode(image, width) for width in widths}
