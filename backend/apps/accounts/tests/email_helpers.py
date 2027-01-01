"""Parcours de l'adresse e-mail (BE-014-a). Domaines `example.com` uniquement."""

from __future__ import annotations

from typing import cast

from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.tokens import issue_tokens
from apps.core.crypto import blind_index
from apps.core.mailer import InMemoryEmailSender
from apps.core.redis_client import get_redis
from apps.core.sms_providers import InMemorySmsSender

from .factories import UserFactory
from .otp_helpers import code_in

EMAIL = "awa@example.com"
NEW_EMAIL = "mariama@example.org"
ADD_URL = "/api/v1/me/email/"
CONFIRM_URL = "/api/v1/me/email/confirmation/"
VERIFY_EMAIL_URL = "/api/v1/me/email/verify/"
REMOVE_URL = "/api/v1/me/email/removal/"
CHANNELS_URL = "/api/v1/auth/channels/"
IP = "10.7.7.7"


def member(**kwargs) -> User:
    return cast(User, UserFactory(verified=True, **kwargs))


def give_email(user: User, email: str = EMAIL) -> User:
    """Pose une adresse vérifiée sans passer par le parcours."""
    from apps.accounts.email_address import email_lookup_key

    user.email = email
    user.email_hash = blind_index(email_lookup_key(email))
    user.email_verified_at = timezone.now()
    user.save(update_fields=["email", "email_hash", "email_verified_at"])
    return user


def sign_in(client, user: User):
    from apps.accounts.models import Device

    device = Device.objects.create(user=user, device_id="1b6f3c1e-8a52-4d0a-9c1b-2f7e5a4d9c11")
    issued = issue_tokens(user, device)
    device.start_session(issued.refresh_jti)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {issued.access}")
    return client


def post(client, url, body, ip=IP):
    return client.post(url, body, format="json", REMOTE_ADDR=ip)


def confirmation(client, channel="sms", ip=IP) -> dict[str, str]:
    """Demande le code de confirmation et le lit dans le message reçu."""
    response = post(client, CONFIRM_URL, {"channel": channel}, ip=ip)
    assert response.status_code == 202, response.content
    if channel == "sms":
        code = code_in(InMemorySmsSender.sent[-1].message)
    else:
        code = code_in(InMemoryEmailSender.sent[-1].text)
    return {"challenge_id": response.json()["challenge_id"], "code": code}


def start_link(client, email=EMAIL, proof=None):
    return post(client, ADD_URL, {"email": email, **(proof or confirmation(client))})


def link(client, email=EMAIL) -> dict[str, str]:
    """Ajout complet jusqu'au code reçu par la nouvelle adresse."""
    response = start_link(client, email)
    assert response.status_code == 202, response.content
    return {
        "challenge_id": response.json()["challenge_id"],
        "code": code_in(InMemoryEmailSender.sent[-1].text),
    }


def forget_quotas() -> None:
    redis = get_redis()
    for key in redis.keys("otp:quota:*"):
        redis.delete(key)
