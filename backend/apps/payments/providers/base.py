"""Contrat commun des opérateurs de paiement (BE-046, repris tel quel par BE-047) et appel HTTP.

Un adaptateur ne fait que traduire le protocole d'un opérateur : il n'écrit rien en base et ne
décide d'aucun état de commande (voir `services.py`). Il ne lit jamais le numéro du payeur dans les
réponses ou les notifications. Ses exceptions ne portent ni corps, ni URL, ni secret.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Protocol

import requests
from requests.adapters import HTTPAdapter

# 4xx qui ne disent pas si la demande a été prise en compte (doublon, délai, débit).
_UNCERTAIN_4XX = frozenset({408, 409, 425, 429})


class PaymentState(StrEnum):
    PENDING = "pending"
    PAID = "paid"
    FAILED = "failed"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class InitiationRequest:
    merchant_reference: str  # notre référence de commande
    amount: int  # GNF, fixé par le serveur
    currency: str
    return_url: str
    cancel_url: str
    notification_url: str
    # Opérateurs qui poussent la demande sur le téléphone (MTN MoMo) : transmis, jamais conservé.
    payer_phone: str = field(default="", repr=False)


@dataclass(frozen=True)
class InitiationResult:
    reference: str  # référence d'initiation chez l'opérateur
    payment_url: str = ""  # vide si le paiement se valide sur le téléphone


@dataclass(frozen=True)
class PaymentReport:
    """Ce que l'opérateur dit d'un paiement (notification ou interrogation). `amount` et
    `currency` sont vides quand l'opérateur ne les donne pas."""

    state: PaymentState
    transaction_reference: str = ""
    amount: int | None = None
    currency: str = ""
    merchant_reference: str = ""


class ProviderError(Exception):
    pass


class ProviderRejected(ProviderError):
    """Rien n'a été créé chez l'opérateur (refus net, ou demande jamais partie)."""


class ProviderUncertain(ProviderError):
    """Résultat inconnu : la demande a pu être prise en compte."""


class WebhookSignatureError(ProviderError):
    pass


class WebhookUnreadableError(ProviderError):
    pass


class PaymentProvider(Protocol):
    operator: str
    allowed_networks: tuple[str, ...]  # sources des notifications ; vide : toutes

    def initiate(self, request: InitiationRequest) -> InitiationResult:
        """Lève `ProviderRejected` ou `ProviderUncertain`."""

    def can_query(self, initiation_reference: str) -> bool:
        """L'interrogation du statut est-elle possible avec ce qu'on connaît ?"""

    def query_status(
        self, *, merchant_reference: str, amount: int, initiation_reference: str
    ) -> PaymentReport:
        """Lève `ProviderError` si l'opérateur ne donne pas de réponse exploitable."""

    def read_webhook(self, body: bytes, headers: Mapping[str, str]) -> PaymentReport:
        """Vérifie la signature sur le corps brut AVANT de le lire."""


def post(url: str, *, timeout: tuple[float, float], **kwargs: Any) -> dict[str, Any]:
    """POST sans nouvelle tentative ni redirection ni proxy d'environnement ; réponse JSON."""
    try:
        with requests.Session() as session:
            session.trust_env = False
            session.mount("https://", HTTPAdapter(max_retries=0))
            session.mount("http://", HTTPAdapter(max_retries=0))
            response = session.post(url, timeout=timeout, allow_redirects=False, **kwargs)
    except requests.exceptions.ConnectTimeout:
        raise ProviderRejected("connect_timeout") from None
    except requests.RequestException as exc:
        raise ProviderUncertain(type(exc).__name__) from None
    code = response.status_code
    if 400 <= code < 500 and code not in _UNCERTAIN_4XX:
        raise ProviderRejected(f"http_{code}")
    if not 200 <= code < 300:
        raise ProviderUncertain(f"http_{code}")
    try:
        data = response.json()
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict):
        raise ProviderUncertain("invalid_response")
    return data
