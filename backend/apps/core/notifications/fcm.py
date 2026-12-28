"""Envoi push par Firebase Cloud Messaging, API HTTP v1.

Jeton d'accès OAuth obtenu avec une assertion JWT signée (RS256) par le compte de service,
gardé en mémoire du processus seulement. Désactivé sans configuration complète. Comme pour les
SMS : délais explicites, aucun retry implicite, pas de redirection, pas de proxy d'environnement.
Ni jeton, ni clé, ni corps de réponse dans les journaux.
"""

from __future__ import annotations

import base64
import enum
import json
import logging
import time
from collections.abc import Mapping
from typing import Any

import requests
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from django.conf import settings
from django.views.decorators.debug import sensitive_variables
from requests.adapters import HTTPAdapter

logger = logging.getLogger(__name__)

TOKEN_URL = "https://oauth2.googleapis.com/token"  # noqa: S105  # nosec B105
SEND_URL = "https://fcm.googleapis.com/v1/projects/{project}/messages:send"
SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
ASSERTION_LIFETIME = 3600
EXPIRY_MARGIN = 60
# Au-delà, une notification pas encore remise n'a plus d'intérêt.
MESSAGE_TTL_SECONDS = 86400

_cached: tuple[str, float] | None = None


class Outcome(enum.Enum):
    SENT = "sent"
    INVALID_TOKEN = "invalid_token"  # noqa: S105  # nosec B105
    UNAVAILABLE = "unavailable"  # panne : à réessayer
    REJECTED = "rejected"  # refus définitif


class _TokenUnavailableError(Exception):
    pass


def is_configured() -> bool:
    return all((settings.FCM_PROJECT_ID, settings.FCM_CLIENT_EMAIL, settings.FCM_PRIVATE_KEY))


def reset_access_token() -> None:
    global _cached
    _cached = None


def _post(url: str, **kwargs: Any) -> requests.Response:
    with requests.Session() as session:
        session.trust_env = False
        session.mount("https://", HTTPAdapter(max_retries=0))
        return session.post(
            url,
            timeout=(float(settings.FCM_CONNECT_TIMEOUT), float(settings.FCM_READ_TIMEOUT)),
            allow_redirects=False,
            **kwargs,
        )


def _segment(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()


@sensitive_variables()
def _assertion(now: int) -> str:
    pem = str(settings.FCM_PRIVATE_KEY).replace("\\n", "\n").encode()
    key = serialization.load_pem_private_key(pem, password=None)
    if not isinstance(key, rsa.RSAPrivateKey):
        raise ValueError("Clé RSA attendue.")
    claims = {
        "iss": settings.FCM_CLIENT_EMAIL,
        "scope": SCOPE,
        "aud": TOKEN_URL,
        "iat": now,
        "exp": now + ASSERTION_LIFETIME,
    }
    header = {"alg": "RS256", "typ": "JWT"}
    content = ".".join(_segment(json.dumps(part).encode()) for part in (header, claims))
    return f"{content}.{_segment(key.sign(content.encode(), padding.PKCS1v15(), hashes.SHA256()))}"


@sensitive_variables()
def _access_token() -> str:
    global _cached
    now = time.time()
    if _cached and now < _cached[1]:
        return _cached[0]
    try:
        response = _post(
            TOKEN_URL,
            data={
                "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                "assertion": _assertion(int(now)),
            },
        )
        if response.status_code != 200:
            raise _TokenUnavailableError(f"http_{response.status_code}")
        data = response.json()
        _cached = (str(data["access_token"]), now + int(data["expires_in"]) - EXPIRY_MARGIN)
    except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
        raise _TokenUnavailableError(type(exc).__name__) from None
    return _cached[0]


def _message(
    token: str, title: str, body: str, data: Mapping[str, str], key: str
) -> dict[str, Any]:
    """`key` : deux envois de la même notification n'en affichent qu'une."""
    ttl = MESSAGE_TTL_SECONDS
    return {
        "token": token,
        "notification": {"title": title, "body": body},
        "data": dict(data),
        "android": {"ttl": f"{ttl}s", "notification": {"tag": key}},
        "apns": {
            "headers": {
                "apns-collapse-id": key,
                "apns-expiration": str(int(time.time()) + ttl),
            }
        },
        "webpush": {"headers": {"TTL": str(ttl)}, "notification": {"tag": key}},
    }


@sensitive_variables()
def send(token: str, *, title: str, body: str, data: Mapping[str, str], key: str) -> Outcome:
    message = _message(token, title, body, data, key)
    try:
        response = _post(
            SEND_URL.format(project=settings.FCM_PROJECT_ID),
            headers={"Authorization": f"Bearer {_access_token()}"},
            json={"message": message},
        )
    except _TokenUnavailableError as exc:
        logger.error("fcm_access_token_failed", extra={"error_type": str(exc)})
        return Outcome.UNAVAILABLE
    except requests.RequestException as exc:
        logger.warning("fcm_send_failed", extra={"error_type": type(exc).__name__})
        return Outcome.UNAVAILABLE
    outcome = _classify(response)
    if outcome is not Outcome.SENT:
        # Un refus qui ne vise pas le jeton trahit une configuration fautive : à surveiller.
        level = logging.ERROR if outcome is Outcome.REJECTED else logging.WARNING
        logger.log(
            level,
            "fcm_send_failed",
            extra={"http_status": response.status_code, "outcome": outcome.value},
        )
    return outcome


def _classify(response: requests.Response) -> Outcome:
    status = response.status_code
    if status == 200:
        return Outcome.SENT
    if status == 401:
        reset_access_token()
        return Outcome.UNAVAILABLE
    if status == 429 or status >= 500 or 300 <= status < 400:
        return Outcome.UNAVAILABLE
    return Outcome.INVALID_TOKEN if _names_the_token(response) else Outcome.REJECTED


def _names_the_token(response: requests.Response) -> bool:
    """Le refus désigne-t-il le jeton lui-même (désinscrit ou mal formé) ?"""
    try:
        details = response.json()["error"]["details"]
        return any(
            detail.get("errorCode") == "UNREGISTERED"
            or any(v.get("field") == "message.token" for v in detail.get("fieldViolations", []))
            for detail in details
        )
    except (ValueError, KeyError, TypeError, AttributeError):
        return False
