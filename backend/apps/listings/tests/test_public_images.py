"""Service public des médias, consommé par les autres modules (galerie, BE-022)."""

import uuid
from io import BytesIO

import pytest
from PIL import Image

from apps.listings import imaging, services
from apps.listings.models import Media

from .factories import MediaFactory, ReadyMediaFactory
from .helpers import make_image_bytes

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    "size",
    [(1600, 1200), (1200, 1600), (300, 200), (2999, 1001), (1001, 2999), (4000, 37), (7, 3000)],
)
def test_announced_thumbnail_sizes_match_the_files_really_produced(size):
    produced = imaging.process(make_image_bytes("PNG", size))
    media = ReadyMediaFactory(width=produced.width, height=produced.height)
    described = services.public_images([media.pk])[media.pk]
    for width, data in produced.variants.items():
        real = Image.open(BytesIO(data)).size
        image = described[str(width)]
        assert (image.width, image.height) == real, (size, width)


def test_only_public_thumbnail_addresses_are_given():
    media = ReadyMediaFactory()
    images = services.public_images([media.pk])[media.pk]
    assert sorted(images, key=int) == ["200", "600", "1200"]
    for width, image in images.items():
        assert image.url == f"https://media.boutik224.test/media/{media.pk}/{width}.webp"


def test_media_that_are_not_ready_or_unknown_have_no_images():
    pending = MediaFactory()
    deleted = ReadyMediaFactory()
    deleted.transition_to(Media.Status.DELETED)
    assert services.public_images([pending.pk, deleted.pk, uuid.uuid4()]) == {}


def test_state_of_a_media_is_only_given_to_its_owner():
    media = ReadyMediaFactory()
    other = MediaFactory()
    assert services.media_state(media.owner_id, media.pk) == services.STATE_READY
    assert services.media_state(other.owner_id, media.pk) is None
    assert services.media_state(media.owner_id, uuid.uuid4()) is None


def test_a_deleted_media_has_no_state():
    media = ReadyMediaFactory()
    media.transition_to(Media.Status.DELETED)
    assert services.media_state(media.owner_id, media.pk) is None
