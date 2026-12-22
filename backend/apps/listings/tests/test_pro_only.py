"""H7 (décision produit) : l'envoi de médias est réservé aux comptes professionnels (MVP)."""

import pytest

from apps.accounts.models import User
from apps.core.models import OutboxEvent
from apps.listings import storage
from apps.listings.models import Media
from apps.listings.tests.helpers import (
    OTHER_PHONE,
    PHONE,
    UPLOAD_URL,
    client_for,
    make_image_bytes,
    make_user,
    media_url,
)

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("s3")]

NON_PRO_ROLES = [User.Role.CLIENT, User.Role.AMBASSADOR, User.Role.MODERATOR]


def request_upload(client):
    return client.post(UPLOAD_URL, {"content_type": "image/png", "size": 10}, format="json")


@pytest.mark.parametrize("role", NON_PRO_ROLES)
def test_upload_url_is_refused_to_non_professional_accounts(role):
    client = client_for(make_user(role=role))
    response = request_upload(client)
    assert response.status_code == 403
    body = response.json()
    assert body["code"] == "not_professional"
    assert set(body) == {"code", "message", "details"}
    assert not Media.objects.exists()


def test_a_professional_account_can_still_upload():
    assert request_upload(client_for(make_user(role=User.Role.PRO))).status_code == 201


def test_refused_requests_do_not_consume_the_quota(settings):
    settings.MEDIA_UPLOAD_LIMIT = 1
    client_user = make_user(role=User.Role.CLIENT)
    for _ in range(3):
        assert request_upload(client_for(client_user)).status_code == 403  # jamais 429
    assert request_upload(client_for(make_user(OTHER_PHONE, role=User.Role.PRO))).status_code == 201


def test_unauthenticated_requests_still_get_401():
    assert request_upload(client_for(None)).status_code == 401


def test_complete_is_refused_to_a_non_professional_account():
    user = make_user(
        PHONE, role=User.Role.CLIENT
    )  # ex-pro rétrogradé, ou média créé avant la règle
    media = Media.objects.create(
        owner=user, content_type="image/jpeg", declared_size=5, original_key="uploads/u/x"
    )
    storage.get_storage().put(media.original_key, make_image_bytes(), content_type="image/jpeg")
    response = client_for(user).post(media_url(media.pk, "complete/"))
    assert response.status_code == 403
    assert response.json()["code"] == "not_professional"
    media.refresh_from_db()
    assert media.status == Media.Status.PENDING
    assert not OutboxEvent.objects.filter(event_type="media.uploaded").exists()


def test_reading_own_media_stays_possible_for_a_non_professional_owner():
    user = make_user(role=User.Role.CLIENT)
    media = Media.objects.create(
        owner=user, content_type="image/jpeg", declared_size=5, original_key="uploads/u/y"
    )
    assert client_for(user).get(media_url(media.pk)).status_code == 200
