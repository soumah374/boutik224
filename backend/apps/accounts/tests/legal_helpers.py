"""Versions publiées pour les tests des accords (BE-075)."""

from rest_framework.test import APIClient

from apps.accounts.models import User

PUBLIC_URL = "/api/v1/legal/"
ACCEPT_URL = "/api/v1/me/legal-acceptances/"
ME_URL = "/api/v1/me/"

TERMS = "2027-03-01"
PRIVACY = "2027-02-01"
PROFILE = "2027-01-15"


def publish(settings, *, terms=TERMS, terms_required=None, privacy=PRIVACY, privacy_required=None):
    settings.LEGAL_TERMS_VERSION = terms
    settings.LEGAL_TERMS_REQUIRED_VERSION = terms_required or terms
    settings.LEGAL_PRIVACY_VERSION = privacy
    settings.LEGAL_PRIVACY_REQUIRED_VERSION = privacy_required or privacy


def unpublish(settings):
    for name in ("TERMS", "TERMS_REQUIRED", "PRIVACY", "PRIVACY_REQUIRED", "PUBLIC_PROFILE"):
        setattr(settings, f"LEGAL_{name}_VERSION", "")


def client_of(user: User) -> APIClient:
    client = APIClient()
    client.force_authenticate(user)
    return client


def accept(user: User, terms=TERMS, privacy=PRIVACY):
    return client_of(user).post(
        ACCEPT_URL, {"terms_version": terms, "privacy_version": privacy}, format="json"
    )
