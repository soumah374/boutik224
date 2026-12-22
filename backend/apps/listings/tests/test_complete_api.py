"""POST /api/v1/media/{id}/complete/ et GET /api/v1/media/{id}/."""

from unittest import mock

import pytest

from apps.core.models import OutboxEvent
from apps.listings import storage
from apps.listings.models import Media
from apps.listings.tests.helpers import (
    OTHER_PHONE,
    client_for,
    make_image_bytes,
    make_user,
    media_url,
)

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("s3")]


def pending_media(user, *, body: bytes | None, content_type="image/jpeg") -> Media:
    media = Media.objects.create(
        owner=user,
        content_type=content_type,
        declared_size=len(body or b"x"),
        original_key="uploads/u/abc",
    )
    if body is not None:
        storage.get_storage().put(media.original_key, body, content_type=content_type)
    return media


def complete(client, media):
    return client.post(media_url(media.pk, "complete/"))


def test_complete_registers_the_media_and_queues_processing():
    user = make_user()
    media = pending_media(user, body=make_image_bytes())
    response = complete(client_for(user), media)
    assert response.status_code == 200
    assert response.json()["status"] == "uploaded"
    media.refresh_from_db()
    assert media.status == Media.Status.UPLOADED
    event = OutboxEvent.objects.get(event_type="media.uploaded")
    assert event.payload == {"media_id": str(media.pk)}


def test_complete_is_idempotent():
    user = make_user()
    media = pending_media(user, body=make_image_bytes())
    complete(client_for(user), media)
    response = complete(client_for(user), media)
    assert response.status_code == 200
    assert OutboxEvent.objects.filter(event_type="media.uploaded").count() == 1


def test_complete_without_upload_is_a_conflict():
    user = make_user()
    media = pending_media(user, body=None)
    response = complete(client_for(user), media)
    assert response.status_code == 409
    assert response.json()["code"] == "upload_missing"
    media.refresh_from_db()
    assert media.status == Media.Status.PENDING


def test_complete_rejects_a_non_image_even_with_an_image_content_type():
    user = make_user()
    media = pending_media(user, body=b"%PDF-1.4 not an image at all")
    response = complete(client_for(user), media)
    assert response.status_code == 422
    assert response.json()["code"] == "invalid_image"
    media.refresh_from_db()
    assert media.status == Media.Status.FAILED
    assert storage.get_storage().head(media.original_key) is None
    assert not OutboxEvent.objects.filter(event_type="media.uploaded").exists()


def test_complete_rejects_an_oversized_object():
    user = make_user()
    media = pending_media(user, body=b"\xff\xd8\xff" + b"0" * (5 * 1024 * 1024 + 10))
    response = complete(client_for(user), media)
    assert response.status_code == 400
    assert response.json()["code"] == "file_too_large"
    media.refresh_from_db()
    assert media.status == Media.Status.FAILED
    assert storage.get_storage().head(media.original_key) is None


def test_complete_of_someone_elses_media_is_404():
    owner = make_user()
    media = pending_media(owner, body=make_image_bytes())
    stranger = make_user(OTHER_PHONE)
    assert complete(client_for(stranger), media).status_code == 404
    assert client_for(stranger).get(media_url(media.pk)).status_code == 404


def test_complete_requires_authentication():
    media = pending_media(make_user(), body=make_image_bytes())
    assert complete(client_for(None), media).status_code == 401


def test_unknown_media_is_404():
    user = make_user()
    assert client_for(user).post(media_url("not-a-uuid", "complete/")).status_code == 404
    assert (
        client_for(user)
        .post(media_url("11111111-1111-1111-1111-111111111111", "complete/"))
        .status_code
        == 404
    )


def test_get_shows_status_without_urls_until_ready():
    user = make_user()
    media = pending_media(user, body=make_image_bytes())
    data = client_for(user).get(media_url(media.pk)).json()
    assert data["status"] == "pending"
    assert data["variants"] == {}


def test_get_shows_public_urls_when_ready(settings):
    settings.MEDIA_PUBLIC_BASE_URL = "https://cdn.example.test"
    user = make_user()
    media = pending_media(user, body=None)
    media.transition_to(Media.Status.UPLOADED)
    media.transition_to(Media.Status.READY)
    media.width, media.height = 1200, 900
    media.save()
    data = client_for(user).get(media_url(media.pk)).json()
    assert data["status"] == "ready"
    assert data["variants"] == {
        "200": f"https://cdn.example.test/media/{media.pk}/200.webp",
        "600": f"https://cdn.example.test/media/{media.pk}/600.webp",
        "1200": f"https://cdn.example.test/media/{media.pk}/1200.webp",
    }
    assert (data["width"], data["height"]) == (1200, 900)


def test_concurrent_completions_publish_a_single_event():
    """Deux requêtes lisent « pending » avant la première transition (double clic)."""
    from apps.listings import selectors, services

    user = make_user()
    media = pending_media(user, body=make_image_bytes())
    stale = [selectors.get_media_of(user.pk, media.pk) for _ in range(2)]
    with mock.patch.object(selectors, "get_media_of", side_effect=stale):
        services.complete_upload(user, media.pk)
        services.complete_upload(user, media.pk)
    assert OutboxEvent.objects.filter(event_type="media.uploaded").count() == 1
