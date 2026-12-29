"""Aides des tests de notifications (BE-061) : sessions connectées et faux jetons FCM."""

import uuid

from rest_framework.test import APIClient

from apps.accounts.models import Device
from apps.accounts.tests.factories import UserFactory
from apps.accounts.tokens import issue_tokens

PUSH_URL = "/api/v1/me/push-token/"


def fcm_token(label: str = "a") -> str:
    return f"fcm-{label}:APA91b" + label * 40


def session(user=None):
    """(utilisateur, appareil, client API authentifié par l'access de cet appareil)."""
    user = user or UserFactory()
    device = Device.objects.create(user=user, device_id=uuid.uuid4())
    tokens = issue_tokens(user, device)
    device.start_session(tokens.refresh_jti)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens.access}")
    return user, device, client
