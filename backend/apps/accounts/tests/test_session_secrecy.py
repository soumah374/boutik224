"""Aucun jeton, jti ni numéro dans les logs des endpoints de session (BE-013)."""

import logging

import pytest
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import Device

from .otp_helpers import DEVICE, OTHER_DEVICE, PHONE
from .session_helpers import list_devices, login, logout, refresh, revoke_device

pytestmark = pytest.mark.django_db

PHONE_FORMS = ["622123456", "622 12 34 56", "+224622123456", "224622123456"]


def test_nothing_sensitive_is_logged_on_session_paths(api_client, sms_outbox, caplog, settings):
    caplog.set_level(logging.DEBUG)
    settings.REFRESH_IP_LIMIT = 6
    a = login(api_client, sms_outbox, device_id=DEVICE)
    b = login(api_client, sms_outbox, device_id=OTHER_DEVICE)
    r2 = refresh(api_client, a["refresh"]).json()
    replay = refresh(api_client, a["refresh"]).json()  # rejeu dans le délai (BE-013-b)
    settings.REFRESH_REUSE_GRACE_SECONDS = 0
    refresh(api_client, a["refresh"])  # réutilisation
    refresh(api_client, "garbage")
    list_devices(api_client, b["access"])
    revoke_device(api_client, b["access"], OTHER_DEVICE)
    logout(api_client, b["access"])
    for _ in range(4):
        refresh(api_client, r2["refresh"])  # jusqu'au 429
    jtis = {str(RefreshToken(t)["jti"]) for t in (a["refresh"], b["refresh"], r2["refresh"])}
    jtis |= {d.refresh_jti for d in Device.objects.all() if d.refresh_jti}
    chunks = []
    for record in caplog.records:
        chunks += [record.getMessage(), str(record.__dict__), record.exc_text or ""]
    logged = "\n".join(chunks)
    assert any(r.getMessage() == "refresh_token_reuse_detected" for r in caplog.records)
    assert any(r.getMessage() == "refresh_token_replay_accepted" for r in caplog.records)
    for secret in (
        a["access"],
        a["refresh"],
        b["access"],
        b["refresh"],
        r2["access"],
        r2["refresh"],
        replay["access"],
        replay["refresh"],
        *jtis,
    ):
        assert str(secret) not in logged
    for form in PHONE_FORMS:
        assert form not in logged
    # Le journal d'accès contient le chemin `/devices/<uuid>/` (identifiant d'installation
    # pseudonyme, sans lien avec le numéro) : on vérifie qu'il n'apparaît nulle part ailleurs.
    elsewhere = "\n".join(
        c for c in logged.split("\n") if "/api/v1/auth/devices/" not in c and "'path'" not in c
    )
    assert DEVICE not in elsewhere
    assert PHONE not in logged
