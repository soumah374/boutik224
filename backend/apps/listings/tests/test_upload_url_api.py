"""POST /api/v1/media/upload-url/ : URL présignée de dépôt direct."""

import base64
import json

import pytest
import requests

from apps.listings import storage
from apps.listings.models import Media
from apps.listings.tasks import process_media
from apps.listings.tests.helpers import (
    UPLOAD_URL,
    client_for,
    make_image_bytes,
    make_user,
    media_url,
)

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("s3")]

MAX = 5 * 1024 * 1024


def post(client, **body):
    return client.post(UPLOAD_URL, body, format="json")


def test_returns_a_presigned_post_valid_ten_minutes():
    user = make_user()
    response = post(client_for(user), content_type="image/jpeg", size=204_800)
    assert response.status_code == 201
    data = response.json()
    media = Media.objects.get()
    assert data["media_id"] == str(media.pk)
    assert data["expires_in"] == 600
    assert data["max_bytes"] == MAX
    assert data["upload"]["url"]
    fields = data["upload"]["fields"]
    assert fields["Content-Type"] == "image/jpeg"
    assert fields["key"].startswith(f"uploads/{user.pk}/")
    policy = json.loads(base64.b64decode(fields["policy"]))
    assert ["content-length-range", 1, MAX] in policy["conditions"]
    assert (media.owner_id, media.status, media.declared_size) == (user.pk, "pending", 204_800)
    assert media.original_key == fields["key"]


@pytest.mark.parametrize("content_type", ["image/jpeg", "image/png", "image/webp"])
def test_accepts_the_three_image_types(content_type):
    assert post(client_for(make_user()), content_type=content_type, size=1000).status_code == 201


@pytest.mark.parametrize(
    "content_type",
    ["application/pdf", "image/svg+xml", "image/gif", "text/html", "video/mp4", "image/jpeg; x=1"],
)
def test_refuses_non_image_types(content_type):
    response = post(client_for(make_user()), content_type=content_type, size=1000)
    assert response.status_code == 400
    assert response.json()["code"] == "validation_error"
    assert "content_type" in response.json()["details"]
    assert Media.objects.count() == 0


def test_refuses_files_over_five_megabytes():
    response = post(client_for(make_user()), content_type="image/jpeg", size=MAX + 1)
    assert response.status_code == 400
    assert "size" in response.json()["details"]
    assert Media.objects.count() == 0


def test_accepts_exactly_five_megabytes():
    assert post(client_for(make_user()), content_type="image/png", size=MAX).status_code == 201


@pytest.mark.parametrize("size", [0, -1, "abc", 1.5, None])
def test_refuses_invalid_sizes(size):
    response = post(client_for(make_user()), content_type="image/png", size=size)
    assert response.status_code == 400


def test_requires_authentication():
    response = post(client_for(None), content_type="image/png", size=10)
    assert response.status_code == 401


def test_is_rate_limited_per_user(settings):
    settings.MEDIA_UPLOAD_LIMIT = 2
    client = client_for(make_user())
    assert post(client, content_type="image/png", size=10).status_code == 201
    assert post(client, content_type="image/png", size=10).status_code == 201
    response = post(client, content_type="image/png", size=10)
    assert response.status_code == 429
    assert response.json()["code"] == "rate_limited"
    assert "Retry-After" in response


def test_each_call_creates_a_distinct_media_and_key():
    client = client_for(make_user())
    first = post(client, content_type="image/png", size=10).json()
    second = post(client, content_type="image/png", size=10).json()
    assert first["media_id"] != second["media_id"]
    assert first["upload"]["fields"]["key"] != second["upload"]["fields"]["key"]


def test_presigned_post_can_be_used_to_upload_then_complete_and_process():
    """Parcours complet contre S3 simulé : demande, dépôt, confirmation, worker."""
    client = client_for(make_user())
    ticket = post(client, content_type="image/jpeg", size=5000).json()
    body = make_image_bytes()
    response = requests.post(  # noqa: S113 - S3 simulé par moto, aucun réseau réel
        ticket["upload"]["url"],
        data=ticket["upload"]["fields"],
        files={"file": ("photo.jpg", body, "image/jpeg")},
        timeout=5,
    )
    assert response.status_code in (200, 201, 204)
    assert storage.get_storage().head(ticket["upload"]["fields"]["key"]) is not None
    assert client.post(media_url(ticket["media_id"], "complete/")).status_code == 200
    process_media(ticket["media_id"])
    assert client.get(media_url(ticket["media_id"])).json()["status"] == "ready"


def test_quota_is_skipped_when_redis_is_down(monkeypatch):
    import redis

    from apps.listings import services

    def broken(*args, **kwargs):
        raise redis.RedisError("down")

    monkeypatch.setattr(services, "hit", broken)
    assert post(client_for(make_user()), content_type="image/png", size=10).status_code == 201
