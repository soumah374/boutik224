"""Aides des tests des médias (BE-021) : images factices et utilisateurs."""

import io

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
