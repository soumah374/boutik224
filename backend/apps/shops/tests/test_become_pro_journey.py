"""BE-068 : le parcours complet avec les mêmes jetons (aucune reconnexion)."""

import pytest

from apps.accounts.models import Device, User
from apps.accounts.tests.otp_helpers import PHONE
from apps.accounts.tests.session_helpers import bearer, login, refresh
from apps.ambassadors.tests.factories import make_ambassador
from apps.listings.tests.conftest import s3  # noqa: F401 - fixture du S3 simulé
from apps.listings.tests.helpers import UPLOAD_URL

from .helpers import SHOPS_URL

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("s3")]

ME_URL = "/api/v1/me/"
REFERRAL_URL = "/api/v1/ambassadors/referral/"
UPLOAD = {"content_type": "image/png", "size": 10}


def test_client_creates_a_shop_and_works_as_a_professional_with_the_same_tokens(
    api_client, sms_outbox
):
    ambassador = make_ambassador()
    issued = login(api_client, sms_outbox, phone=PHONE)
    auth = bearer(issued["access"])
    assert api_client.get(ME_URL, **auth).json()["role"] == "client"
    refused = api_client.post(UPLOAD_URL, UPLOAD, format="json", **auth)
    assert (refused.status_code, refused.json()["code"]) == (403, "not_professional")

    created = api_client.post(SHOPS_URL, {"name": "Atelier"}, format="json", **auth)

    assert created.status_code == 201, created.content
    assert api_client.get(ME_URL, **auth).json()["role"] == "pro"
    assert api_client.post(UPLOAD_URL, UPLOAD, format="json", **auth).status_code == 201
    referral = api_client.post(REFERRAL_URL, {"code": ambassador.code}, format="json", **auth)
    assert referral.status_code == 201, referral.content
    assert refresh(api_client, issued["refresh"]).status_code == 200
    user = User.objects.get(shop__pk=created.json()["id"])
    assert not Device.objects.filter(user=user, revoked_at__isnull=False).exists()
