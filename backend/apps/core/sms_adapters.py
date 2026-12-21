"""Adaptateurs HTTP SMS : agrégateur et opérateur.

AVERTISSEMENT : aucune API réelle n'est spécifiée. Les deux contrats ci-dessous (chemins,
en-têtes d'authentification, corps JSON, vocabulaire des statuts) sont HYPOTHÉTIQUES et ne
reproduisent aucun fournisseur existant. Chaque adaptateur isole son mapping dans quatre
méthodes (`_send_request`, `_parse_send`, `_status_request`, `_parse_status`) et un dictionnaire
de statuts : caler un fournisseur réel ne touche que ces éléments (voir docs/handoffs/BE-014.md).

Garanties communes (classe de base) :
- `requests` avec session jetable, délais de connexion et de lecture explicites et obligatoires,
  AUCUN retry implicite (`max_retries=0`), pas de suivi des redirections (l'en-tête
  d'authentification ne doit pas partir ailleurs), vérification TLS, pas de proxy ni `.netrc`
  d'environnement ;
- la clé d'API n'est que dans un en-tête (jamais dans l'URL) ; aucun message d'exception ne
  contient le texte du SMS, le numéro, la clé ni le corps de la réponse du fournisseur ;
- classification : 5xx, 429, 408, 401, 403, 3xx, délai dépassé, réseau, réponse inexploitable ->
  `SmsTemporaryError` (on bascule : le problème est propre à ce fournisseur ou à nos identifiants
  chez lui) ; les autres 4xx -> `SmsPermanentError` (message ou numéro refusé : un autre
  fournisseur refuserait aussi).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, ClassVar
from urllib.parse import quote

import requests
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from requests.adapters import HTTPAdapter

from .sms import SmsPermanentError, SmsSendResult, SmsStatus, SmsTemporaryError

# 4xx qui ne concernent pas le message mais le fournisseur ou nos identifiants chez lui.
_PROVIDER_SIDE_4XX = frozenset({401, 402, 403, 408, 425, 429})


@dataclass(frozen=True)
class HttpRequestSpec:
    method: str
    path: str
    headers: Mapping[str, str] = field(default_factory=dict)
    json: Mapping[str, Any] | None = None


class HttpSmsProvider:
    name: ClassVar[str]
    setting_prefix: ClassVar[str]  # ex. « SMS_AGGREGATOR »
    status_map: ClassVar[Mapping[str, SmsStatus]] = {}

    def __init__(self) -> None:
        prefix = self.setting_prefix
        self._base_url = self._required(f"{prefix}_BASE_URL").rstrip("/")
        allowed = ("https://", "http://") if settings.DEBUG else ("https://",)
        if not self._base_url.startswith(allowed):
            raise ImproperlyConfigured(f"{prefix}_BASE_URL doit commencer par https://.")
        self._api_key = self._required(f"{prefix}_API_KEY")
        self._sender = self._required(f"{prefix}_SENDER_ID")
        self._timeout = (
            self._positive(f"{prefix}_CONNECT_TIMEOUT"),
            self._positive(f"{prefix}_READ_TIMEOUT"),
        )

    # ------------------------------------------------------------ réglages
    @staticmethod
    def _required(setting: str) -> str:
        value = str(getattr(settings, setting, "") or "").strip()
        if not value:
            raise ImproperlyConfigured(f"{setting} est obligatoire pour ce fournisseur SMS.")
        return value

    @staticmethod
    def _positive(setting: str) -> float:
        try:
            value = float(getattr(settings, setting))
        except (TypeError, ValueError):
            value = 0.0
        if value <= 0:
            raise ImproperlyConfigured(f"{setting} doit être un nombre de secondes > 0.")
        return value

    # ------------------------------------------------------------ mapping (à caler)
    def _send_request(self, to: str, text: str) -> HttpRequestSpec:
        raise NotImplementedError

    def _parse_send(self, data: Mapping[str, Any]) -> tuple[str, SmsStatus]:
        raise NotImplementedError

    def _status_request(self, provider_message_id: str) -> HttpRequestSpec:
        raise NotImplementedError

    def _parse_status(self, data: Mapping[str, Any]) -> SmsStatus:
        raise NotImplementedError

    def _normalize(self, raw: Any) -> SmsStatus:
        return self.status_map.get(str(raw).strip().lower(), SmsStatus.UNKNOWN)

    # ------------------------------------------------------------ API publique
    def send(self, to: str, text: str, *, purpose: str) -> SmsSendResult:
        response = self._call(self._send_request(to, text))
        data = self._json(response)
        try:
            message_id, status = self._parse_send(data)
        except (KeyError, TypeError, ValueError):
            raise SmsTemporaryError(
                "Réponse du fournisseur inexploitable.",
                error_type="invalid_response",
                http_status=response.status_code,
            ) from None
        return SmsSendResult(
            provider=self.name,
            provider_message_id=message_id,
            status=status,
            http_status=response.status_code,
        )

    def status(self, provider_message_id: str) -> SmsStatus:
        response = self._call(self._status_request(provider_message_id))
        try:
            return self._parse_status(self._json(response))
        except (KeyError, TypeError, ValueError):
            return SmsStatus.UNKNOWN

    # ------------------------------------------------------------ HTTP
    def _call(self, spec: HttpRequestSpec) -> requests.Response:
        try:
            with requests.Session() as session:
                session.trust_env = False
                session.mount("https://", HTTPAdapter(max_retries=0))
                session.mount("http://", HTTPAdapter(max_retries=0))
                response = session.request(
                    spec.method,
                    f"{self._base_url}{spec.path}",
                    headers=dict(spec.headers),
                    json=spec.json,
                    timeout=self._timeout,
                    allow_redirects=False,
                )
        except requests.Timeout:
            raise SmsTemporaryError("Délai dépassé.", error_type="timeout") from None
        except requests.ConnectionError:
            raise SmsTemporaryError("Erreur réseau.", error_type="connection_error") from None
        except requests.RequestException:
            raise SmsTemporaryError("Erreur de requête.", error_type="request_error") from None
        self._raise_for_status(response.status_code)
        return response

    @staticmethod
    def _raise_for_status(code: int) -> None:
        if 200 <= code < 300:
            return
        if code >= 500:
            error_type = "http_5xx"
        elif 300 <= code < 400:
            error_type = "http_redirect"
        elif code in _PROVIDER_SIDE_4XX:
            error_type = "http_4xx_provider"
        elif 400 <= code < 500:
            raise SmsPermanentError(
                f"Refus du fournisseur (HTTP {code}).", error_type="http_4xx", http_status=code
            )
        else:
            error_type = "http_unexpected"
        raise SmsTemporaryError(
            f"Erreur du fournisseur (HTTP {code}).", error_type=error_type, http_status=code
        )

    @staticmethod
    def _json(response: requests.Response) -> Mapping[str, Any]:
        try:
            data = response.json()
        except ValueError:
            data = None
        if not isinstance(data, dict):
            raise SmsTemporaryError(
                "Réponse du fournisseur inexploitable.",
                error_type="invalid_response",
                http_status=response.status_code,
            )
        return data

    @staticmethod
    def _message_id(value: Any) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("identifiant de message absent")
        return value.strip()


class AggregatorSmsProvider(HttpSmsProvider):
    """Agrégateur (contrat HYPOTHÉTIQUE) : POST /v1/messages, jeton Bearer, JSON."""

    name = "aggregator"
    setting_prefix = "SMS_AGGREGATOR"
    status_map: ClassVar[Mapping[str, SmsStatus]] = {
        "queued": SmsStatus.QUEUED,
        "accepted": SmsStatus.QUEUED,
        "sent": SmsStatus.SENT,
        "submitted": SmsStatus.SENT,
        "delivered": SmsStatus.DELIVERED,
        "failed": SmsStatus.FAILED,
        "rejected": SmsStatus.FAILED,
        "undelivered": SmsStatus.FAILED,
        "expired": SmsStatus.FAILED,
    }

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._api_key}"}

    def _send_request(self, to: str, text: str) -> HttpRequestSpec:
        return HttpRequestSpec(
            "POST",
            "/v1/messages",
            self._headers(),
            {"from": self._sender, "to": to, "text": text},
        )

    def _parse_send(self, data: Mapping[str, Any]) -> tuple[str, SmsStatus]:
        return self._message_id(data["id"]), self._normalize(data.get("status", "queued"))

    def _status_request(self, provider_message_id: str) -> HttpRequestSpec:
        return HttpRequestSpec(
            "GET", f"/v1/messages/{quote(provider_message_id, safe='')}", self._headers()
        )

    def _parse_status(self, data: Mapping[str, Any]) -> SmsStatus:
        return self._normalize(data["status"])


class OperatorSmsProvider(HttpSmsProvider):
    """Opérateur (contrat HYPOTHÉTIQUE) : POST /sms/outbound, en-tête X-Api-Key, JSON."""

    name = "operator"
    setting_prefix = "SMS_OPERATOR"
    status_map: ClassVar[Mapping[str, SmsStatus]] = {
        "accepted": SmsStatus.QUEUED,
        "sent": SmsStatus.SENT,
        "delivered": SmsStatus.DELIVERED,
        "failed": SmsStatus.FAILED,
        "rejected": SmsStatus.FAILED,
        "expired": SmsStatus.FAILED,
    }

    def _headers(self) -> dict[str, str]:
        return {"X-Api-Key": self._api_key}

    def _send_request(self, to: str, text: str) -> HttpRequestSpec:
        return HttpRequestSpec(
            "POST",
            "/sms/outbound",
            self._headers(),
            {"sender": self._sender, "recipient": to, "message": text},
        )

    def _parse_send(self, data: Mapping[str, Any]) -> tuple[str, SmsStatus]:
        return self._message_id(data["messageId"]), self._normalize(data.get("state", "ACCEPTED"))

    def _status_request(self, provider_message_id: str) -> HttpRequestSpec:
        return HttpRequestSpec(
            "GET", f"/sms/outbound/{quote(provider_message_id, safe='')}", self._headers()
        )

    def _parse_status(self, data: Mapping[str, Any]) -> SmsStatus:
        return self._normalize(data["state"])
