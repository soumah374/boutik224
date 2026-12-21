"""Aides des tests de session (BE-013) : connexion, appels refresh / logout / appareils."""

import itertools

from .otp_helpers import DEVICE, PHONE, issue_code, verify_otp

REFRESH_URL = "/api/v1/auth/refresh/"
LOGOUT_URL = "/api/v1/auth/logout/"
DEVICES_URL = "/api/v1/auth/devices/"
_ips = itertools.count(1)


def device_url(device_id: str) -> str:
    return f"{DEVICES_URL}{device_id}/"


def login(client, sms_outbox, phone=PHONE, device_id=DEVICE, name="") -> dict:
    """Connexion complète par OTP (faux SMS) depuis une IP neuve ; renvoie le corps des jetons."""
    ip = f"10.9.{next(_ips) // 250}.{next(_ips) % 250 + 1}"
    code = issue_code(client, sms_outbox, phone=phone, ip=ip)
    body = {"body": {"device_name": name}} if name else {}
    response = verify_otp(client, code, phone=phone, device_id=device_id, ip=ip, **body)
    assert response.status_code == 200, response.content
    return response.json()


def refresh(client, token: str, ip: str = "10.7.7.7", **extra):
    return client.post(REFRESH_URL, {"refresh": token}, format="json", REMOTE_ADDR=ip, **extra)


def bearer(token: str) -> dict:
    return {"HTTP_AUTHORIZATION": f"Bearer {token}"}


def logout(client, access: str):
    return client.post(LOGOUT_URL, **bearer(access))


def list_devices(client, access: str):
    return client.get(DEVICES_URL, **bearer(access))


def revoke_device(client, access: str, device_id: str):
    return client.delete(device_url(device_id), **bearer(access))
