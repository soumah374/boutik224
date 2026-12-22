"""Aides des tests des médias (BE-021) : images factices et utilisateurs."""

import io
import struct

from PIL import Image
from rest_framework.test import APIClient

from apps.accounts.models import User

PHONE = "+224622123456"
OTHER_PHONE = "+224622654321"

UPLOAD_URL = "/api/v1/media/upload-url/"


def media_url(media_id, suffix: str = "") -> str:
    return f"/api/v1/media/{media_id}/{suffix}"


def make_user(phone: str = PHONE, role: str = User.Role.PRO) -> User:
    user = User.objects.create_user(phone, role=role)
    user.mark_phone_verified()
    return user


def client_for(user: User | None) -> APIClient:
    client = APIClient()
    if user is not None:
        client.force_authenticate(user)
    return client


def make_image_bytes(
    fmt: str = "JPEG",
    size: tuple[int, int] = (1600, 1200),
    *,
    with_exif: bool = False,
    mode: str = "RGB",
) -> bytes:
    """Image réelle ; `with_exif` ajoute fabricant, orientation et un bloc GPS."""
    image = Image.new(mode, size, (200, 80, 40) if mode == "RGB" else 128)
    kwargs: dict = {}
    if with_exif:
        exif = Image.Exif()
        exif[0x010F] = "CameraMaker"
        exif[0x0112] = 1
        exif[0x8825] = {1: "N", 2: (9.0, 30.0, 0.0), 3: "W", 4: (13.0, 42.0, 0.0)}
        kwargs["exif"] = exif
    buffer = io.BytesIO()
    image.save(buffer, format=fmt, **kwargs)
    return buffer.getvalue()


def _s15(value: float) -> bytes:
    return struct.pack(">i", round(value * 65536))


def _xyz_tag(x: float, y: float, z: float) -> bytes:
    return b"XYZ \x00\x00\x00\x00" + _s15(x) + _s15(y) + _s15(z)


def adobe_rgb_profile() -> bytes:
    """Vrai profil ICC v2 « matriciel » aux primaires d'Adobe RGB (1998), gamma 2,2.

    Construit à la main (Pillow ne sait créer que sRGB/Lab/XYZ) : un profil hors sRGB, comme en
    portent les photos de téléphones récents ou d'appareils photo.
    """
    description = b"Adobe RGB test"
    desc = (
        b"desc\x00\x00\x00\x00"
        + struct.pack(">I", len(description) + 1)
        + description
        + b"\x00"
        + b"\x00" * 8  # Unicode : code de langue et longueur 0
        + b"\x00" * 3
        + b"\x00" * 67  # ScriptCode
    )
    gamma = b"curv\x00\x00\x00\x00" + struct.pack(">IH", 1, round(2.19921875 * 256)) + b"\x00\x00"
    tags: dict[bytes, bytes] = {
        b"desc": desc,
        b"cprt": b"text\x00\x00\x00\x00test\x00",
        b"wtpt": _xyz_tag(0.9642, 1.0, 0.8249),
        b"rXYZ": _xyz_tag(0.6097, 0.3111, 0.0195),
        b"gXYZ": _xyz_tag(0.2053, 0.6257, 0.0609),
        b"bXYZ": _xyz_tag(0.1492, 0.0632, 0.7446),
        b"rTRC": gamma,
        b"gTRC": gamma,
        b"bTRC": gamma,
    }
    offset = 128 + 4 + 12 * len(tags)
    table, body = b"", b""
    for signature, data in tags.items():
        padded = data + b"\x00" * (-len(data) % 4)
        table += signature + struct.pack(">II", offset + len(body), len(data))
        body += padded
    header = (
        struct.pack(">I", offset + len(body))
        + b"\x00\x00\x00\x00"
        + b"\x02\x40\x00\x00mntrRGB XYZ "
        + b"\x07\xe0\x00\x01\x00\x01\x00\x00\x00\x00\x00\x00"  # date
        + b"acsp"
        + b"\x00" * 28
        + _s15(0.9642)
        + _s15(1.0)
        + _s15(0.8249)
        + b"\x00" * 48
    )
    return header + struct.pack(">I", len(tags)) + table + body


def make_wide_gamut_image(fmt: str = "JPEG", size: tuple[int, int] = (64, 48)) -> bytes:
    """Image unie (200, 80, 40) interprétée en Adobe RGB, profil ICC embarqué."""
    image = Image.new("RGB", size, (200, 80, 40))
    buffer = io.BytesIO()
    image.save(buffer, format=fmt, icc_profile=adobe_rgb_profile())
    return buffer.getvalue()
