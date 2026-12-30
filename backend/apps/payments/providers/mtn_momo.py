"""MTN MoMo « Collections » : la demande est poussée sur le téléphone du payeur.

AVERTISSEMENT : ni compte de test ni contrat n'ont été consultés, et la documentation officielle
n'a pu être lue qu'en partie. Points à confirmer : docs/handoffs/BE-047.md. Tout le protocole est
dans ce fichier. Le rappel n'est pas signé : il arrive à une adresse qui contient la référence
aléatoire de la demande, et ne fait que déclencher une interrogation.
"""

from __future__ import annotations

import json
import re
import uuid
from collections.abc import Mapping
from typing import Any

from django.conf import settings

from .base import (
    InitiationRequest,
    InitiationResult,
    PaymentReport,
    PaymentState,
    ProviderOrderRefused,
    ProviderRejected,
    ProviderUncertain,
    WebhookUnreadableError,
    get,
    post,
    send,
    status_refusal,
)

TOKEN_PATH = "/collection/token/"  # noqa: S105  # nosec B105
REQUEST_PATH = "/collection/v1_0/requesttopay"
PAYER_MESSAGE = "Boutik224"
STATES = {
    "SUCCESSFUL": PaymentState.PAID,
    "FAILED": PaymentState.FAILED,
    "PENDING": PaymentState.PENDING,
}
REQUIRED_SETTINGS = ("BASE_URL", "TARGET_ENVIRONMENT", "API_USER", "API_KEY", "SUBSCRIPTION_KEY")
# Montant en chaîne, parfois avec des décimales nulles (« 900.0 ») ; rien n'est arrondi.
_AMOUNT = re.compile(r"([0-9]{1,19})(?:\.0{1,4})?")


def _setting(name: str) -> str:
    return str(getattr(settings, f"MTN_MOMO_{name}", "") or "").strip()


def _amount(value: Any) -> int:
    """-1 si absent ou illisible : jamais égal au montant d'une commande."""
    match = _AMOUNT.fullmatch(str(value)) if type(value) in (str, int, float) else None
    return int(match[1]) if match else -1


def _text(data: Mapping[str, Any], name: str) -> str:
    value = data.get(name)
    return value if isinstance(value, str) else ""


class MtnMomoProvider:
    operator = "mtn_momo"
    uses_notification_token = False
    needs_payer_phone = True

    def __init__(self) -> None:
        self._base_url = _setting("BASE_URL").rstrip("/")
        self._user = (_setting("API_USER"), _setting("API_KEY"))
        self._common = {
            "Ocp-Apim-Subscription-Key": _setting("SUBSCRIPTION_KEY"),
            "X-Target-Environment": _setting("TARGET_ENVIRONMENT"),
        }
        self._currency = _setting("CURRENCY") or "GNF"  # « EUR » en bac à sable
        self._timeout = (
            float(getattr(settings, "MTN_MOMO_CONNECT_TIMEOUT", 3.0)),
            float(getattr(settings, "MTN_MOMO_READ_TIMEOUT", 8.0)),
        )
        self.allowed_networks = tuple(getattr(settings, "MTN_MOMO_ALLOWED_IPS", ()))

    @staticmethod
    def is_configured() -> bool:
        schemes = ("https://", "http://") if settings.DEBUG else ("https://",)
        return all(_setting(name) for name in REQUIRED_SETTINGS) and _setting(
            "BASE_URL"
        ).startswith(schemes)

    # ------------------------------------------------------------------ appels
    def _headers(self) -> dict[str, str]:
        data = post(
            f"{self._base_url}{TOKEN_PATH}",
            auth=self._user,
            headers=self._common,
            timeout=self._timeout,
        )
        token = data.get("access_token")
        if not isinstance(token, str) or not token.isascii() or not token.isprintable():
            raise ProviderUncertain("invalid_token_response")
        return {**self._common, "Authorization": f"Bearer {token}"}

    def new_initiation_reference(self) -> str:
        return str(uuid.uuid4())

    def initiate(self, request: InitiationRequest) -> InitiationResult:
        try:
            headers = self._headers()
        except ProviderUncertain:  # la demande de paiement n'est jamais partie
            raise ProviderRejected("token_unavailable") from None
        send(  # accepté (202), sans corps : l'issue vient par rappel ou interrogation
            "POST",
            f"{self._base_url}{REQUEST_PATH}",
            headers={
                **headers,
                "X-Reference-Id": request.reference,
                "X-Callback-Url": request.notification_url,
            },
            json={
                "amount": str(request.amount),
                "currency": self._currency if request.currency == "GNF" else request.currency,
                "externalId": request.merchant_reference,
                "payer": {"partyIdType": "MSISDN", "partyId": request.payer_phone.lstrip("+")},
                "payerMessage": PAYER_MESSAGE,
                "payeeNote": request.merchant_reference,
            },
            timeout=self._timeout,
        )
        return InitiationResult(reference=request.reference)

    def query_status(
        self, *, merchant_reference: str, amount: int, initiation_reference: str
    ) -> PaymentReport:
        url = f"{self._base_url}{REQUEST_PATH}/{initiation_reference}"
        try:
            headers = self._headers()
        except ProviderRejected:
            raise ProviderUncertain("token_unavailable") from None
        try:
            data = get(url, headers=headers, timeout=self._timeout)
        except ProviderRejected as exc:
            raise status_refusal(exc) from None
        if not isinstance(data.get("status"), str) or data.get("externalId") != merchant_reference:
            raise ProviderOrderRefused("invalid_response")
        return self._report(data)

    # ------------------------------------------------------------------ rappel
    def read_webhook(self, body: bytes, headers: Mapping[str, str]) -> PaymentReport:
        try:
            data = json.loads(body)
        except (ValueError, RecursionError):
            data = None
        if not isinstance(data, dict) or not isinstance(data.get("status"), str):
            raise WebhookUnreadableError("body")
        return self._report(data)

    def _report(self, data: Mapping[str, Any]) -> PaymentReport:
        # Le numéro du payeur, présent dans la réponse, n'est jamais lu. Montant et devise sont
        # toujours donnés par l'opérateur : absents, ils sont faux.
        currency = _text(data, "currency") or "?"
        reference = data.get("financialTransactionId")
        return PaymentReport(
            state=STATES.get(data["status"].upper(), PaymentState.UNKNOWN),
            transaction_reference=str(reference) if type(reference) in (str, int) else "",
            amount=_amount(data.get("amount")),
            currency="GNF" if currency == self._currency else currency,
            merchant_reference=_text(data, "externalId"),
        )
