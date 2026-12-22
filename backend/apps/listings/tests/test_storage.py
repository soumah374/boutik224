"""Interface de stockage et adaptateur S3 (boto3, simulé par moto)."""

import base64
import json
from datetime import UTC, datetime

import pytest
from django.core.exceptions import ImproperlyConfigured

from apps.listings import storage

pytestmark = pytest.mark.usefixtures("s3")

MAX = 5 * 1024 * 1024


def test_put_get_head_delete_roundtrip():
    store = storage.get_storage()
    store.put("a/b.bin", b"hello", content_type="application/octet-stream")
    assert store.head("a/b.bin") == storage.ObjectInfo(
        size=5, content_type="application/octet-stream"
    )
    assert store.get("a/b.bin", max_bytes=100) == b"hello"
    store.delete("a/b.bin")
    assert store.head("a/b.bin") is None


def test_delete_missing_object_is_not_an_error():
    storage.get_storage().delete("nope")


def test_get_refuses_objects_over_the_limit():
    store = storage.get_storage()
    store.put("big", b"x" * 20, content_type="image/jpeg")
    with pytest.raises(storage.ObjectTooLargeError):
        store.get("big", max_bytes=10)


def test_get_missing_object_raises():
    with pytest.raises(storage.ObjectNotFoundError):
        storage.get_storage().get("nope", max_bytes=10)


def test_get_range_reads_only_the_start():
    store = storage.get_storage()
    store.put("r", b"0123456789", content_type="image/jpeg")
    assert store.get_head("r", length=4) == b"0123"


def test_presigned_post_carries_limits_and_a_ten_minute_expiry():
    post = storage.get_storage().presign_post(
        "uploads/1/x", content_type="image/png", max_bytes=MAX, expires_in=600
    )
    assert post.url
    assert post.fields["key"] == "uploads/1/x"
    assert post.fields["Content-Type"] == "image/png"
    policy = json.loads(base64.b64decode(post.fields["policy"]))
    conditions = policy["conditions"]
    assert ["content-length-range", 1, MAX] in conditions
    assert {"key": "uploads/1/x"} in conditions
    assert {"Content-Type": "image/png"} in conditions
    expiration = datetime.fromisoformat(policy["expiration"].replace("Z", "+00:00"))
    remaining = (expiration - datetime.now(UTC)).total_seconds()
    assert 590 <= remaining <= 601


def test_public_url_uses_the_public_base(settings):
    settings.MEDIA_PUBLIC_BASE_URL = "https://cdn.example.test/boutik"
    assert storage.get_storage().public_url("media/x/200.webp") == (
        "https://cdn.example.test/boutik/media/x/200.webp"
    )


def test_missing_configuration_is_reported(settings):
    settings.S3_BUCKET = ""
    storage.get_storage.cache_clear()
    with pytest.raises(ImproperlyConfigured, match="S3_BUCKET"):
        storage.get_storage()


def test_get_head_of_a_missing_object_raises():
    with pytest.raises(storage.ObjectNotFoundError):
        storage.get_storage().get_head("nope", length=4)


def test_a_distinct_public_endpoint_is_used_for_signing(settings):
    settings.S3_ENDPOINT_URL = "http://minio:9000"
    settings.S3_PUBLIC_ENDPOINT_URL = "http://localhost:9000"
    settings.S3_ADDRESSING_STYLE = "path"
    storage.get_storage.cache_clear()
    post = storage.get_storage().presign_post(
        "uploads/1/x", content_type="image/png", max_bytes=MAX, expires_in=600
    )
    assert post.url == "http://localhost:9000/boutik224-test"


def test_delete_prefix_removes_only_the_matching_objects():
    store = storage.get_storage()
    for key in ("media/a/200.webp", "media/a/400.webp", "media/ab/200.webp", "masters/a.webp"):
        store.put(key, b"x", content_type="image/webp")
    store.delete_prefix("media/a/")
    assert store.head("media/a/200.webp") is None
    assert store.head("media/a/400.webp") is None
    assert store.head("media/ab/200.webp") is not None  # préfixe voisin intact
    assert store.head("masters/a.webp") is not None
    store.delete_prefix("media/a/")  # rejouable, préfixe vide


def test_delete_prefix_handles_more_than_one_page_of_objects(settings):
    store = storage.get_storage()
    for index in range(1005):
        store.put(f"many/{index}", b"x", content_type="image/webp")
    store.delete_prefix("many/")
    assert store.head("many/0") is None
    assert store.head("many/1004") is None
