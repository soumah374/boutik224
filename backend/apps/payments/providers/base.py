"""Contrat commun des opérateurs de paiement (BE-046, repris tel quel par BE-047) et appel HTTP.

Un adaptateur ne fait que traduire le protocole d'un opérateur : il n'écrit rien en base et ne
décide d'aucun état de commande (voir `services.py`). Seule l'interrogation du statut vaut preuve
de paiement ; une notification n'est qu'un signal. Il ne lit jamais le numéro du payeur dans les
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
    reference: str = ""  # référence d'initiation choisie par nous (MTN : X-Reference-Id)
    # Opérateurs qui poussent la demande sur le téléphone (MTN MoMo) : transmis, jamais conservé.
    payer_phone: str = field(default="", repr=False)


@dataclass(frozen=True)
class InitiationResult:
    reference: str = field(repr=False)  # ce qu'il faut présenter pour interroger (secret)
    payment_url: str = field(default="", repr=False)  # vide si validation sur le téléphone
    notification_token: str = field(default="", repr=False)


@dataclass(frozen=True)
class PaymentReport:
    """Ce que l'opérateur dit d'un paiement (notification ou interrogation). `amount` et
    `currency` sont vides quand l'opérateur ne les donne pas."""

    state: PaymentState
    transaction_reference: str = ""
    amount: int | None = None
    currency: str = ""
    merchant_reference: str = ""
    notification_token: str = field(default="", repr=False)


class ProviderError(Exception):
    pass


class ProviderRejected(ProviderError):
    """Rien n'a été créé chez l'opérateur (refus net, ou demande jamais partie)."""


class ProviderUncertain(ProviderError):
    """Résultat inconnu : la demande a pu être prise en compte."""


class ProviderOrderRefused(ProviderUncertain):
    """L'opérateur répond, mais ne dit rien de cette commande : ce n'est pas une panne."""


class WebhookUnreadableError(ProviderError):
    pass


class PaymentProvider(Protocol):
    operator: str
    allowed_networks: tuple[str, ...]  # sources des notifications ; vide : toutes
    # Vrai : une notification doit porter le jeton remis au lancement. Faux (MTN) : rappel
    # anonyme, qui ne peut que déclencher une interrogation sous quota.
    # La commande est alors retrouvée par notre référence d'initiation, mise dans l'URL de rappel.
    uses_notification_token: bool
    needs_payer_phone: bool  # demande poussée sur le téléphone : numéro exigé au lancement

    def new_initiation_reference(self) -> str:
        """Référence choisie par nous, enregistrée AVANT l'appel ; vide si l'opérateur la donne."""

    def initiate(self, request: InitiationRequest) -> InitiationResult:
        """Lève `ProviderRejected` ou `ProviderUncertain`."""

    def query_status(
        self, *, merchant_reference: str, amount: int, initiation_reference: str
    ) -> PaymentReport:
        """Lève `ProviderError` si l'opérateur ne donne pas de réponse exploitable."""

    def read_webhook(self, body: bytes, headers: Mapping[str, str]) -> PaymentReport:
        """Lit la notification ; lève `WebhookUnreadableError`."""


def send(
    method: str, url: str, *, timeout: tuple[float, float], **kwargs: Any
) -> requests.Response:
    """Appel sans nouvelle tentative ni redirection ni proxy d'environnement ; réponse 2xx."""
    try:
        with requests.Session() as session:
            session.trust_env = False
            session.mount("https://", HTTPAdapter(max_retries=0))
            session.mount("http://", HTTPAdapter(max_retries=0))
            response = session.request(
                method, url, timeout=timeout, allow_redirects=False, **kwargs
            )
    except requests.exceptions.ConnectTimeout:
        raise ProviderRejected("connect_timeout") from None
    except requests.RequestException as exc:
        raise ProviderUncertain(type(exc).__name__) from None
    code = response.status_code
    if 400 <= code < 500 and code not in _UNCERTAIN_4XX:
        raise ProviderRejected(f"http_{code}")
    if not 200 <= code < 300:
        raise ProviderUncertain(f"http_{code}")
    return response


def _json(response: requests.Response) -> dict[str, Any]:
    try:
        data = response.json()
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict):
        raise ProviderUncertain("invalid_response")
    return data


# Réponses qui visent la commande demandée ; 401, 403 ou un délai visent l'opérateur entier.
_ORDER_REFUSALS = frozenset({"http_400", "http_404", "http_422"})


def status_refusal(exc: ProviderRejected) -> ProviderUncertain:
    """Un refus de l'interrogation ne dit rien du paiement."""
    if str(exc) in _ORDER_REFUSALS:
        return ProviderOrderRefused("status_refused")
    return ProviderUncertain("status_unavailable")


def post(url: str, *, timeout: tuple[float, float], **kwargs: Any) -> dict[str, Any]:
    return _json(send("POST", url, timeout=timeout, **kwargs))


def get(url: str, *, timeout: tuple[float, float], **kwargs: Any) -> dict[str, Any]:
    return _json(send("GET", url, timeout=timeout, **kwargs))
