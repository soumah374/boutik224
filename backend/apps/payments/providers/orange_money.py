"""Orange Money « Web Payment ».

AVERTISSEMENT : aucune documentation contractuelle ni compte de test n'ont été consultés. Les
chemins, noms de champs et statuts s'inspirent de la forme publique de l'API telle qu'on la
connaît ; la SIGNATURE des notifications est une hypothèse (l'API publique nous semble
authentifier par un `notif_token`, pas par une signature). Tout le protocole est dans ce fichier.
Liste des points à confirmer : docs/handoffs/BE-046.md.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import urlsplit

from django.conf import settings

from .base import (
    InitiationRequest,
    InitiationResult,
    PaymentReport,
    PaymentState,
    ProviderRejected,
    ProviderUncertain,
    WebhookSignatureError,
    WebhookUnreadableError,
    post,
)

SIGNATURE_HEADER = "X-Orange-Signature"  # HMAC-SHA256 hexadécimal du corps brut
TOKEN_PATH = "/oauth/v3/token"  # nosec B105 : chemin, pas un secret
PAYMENT_PATH = "/orange-money-webpay/{country}/v1/webpayment"
STATUS_PATH = "/orange-money-webpay/{country}/v1/transactionstatus"
MERCHANT_LABEL = "Boutik224"
STATES = {
    "SUCCESS": PaymentState.PAID,
    "FAILED": PaymentState.FAILED,
    "EXPIRED": PaymentState.FAILED,
    "INITIATED": PaymentState.PENDING,
    "PENDING": PaymentState.PENDING,
}
REQUIRED_SETTINGS = (
    "BASE_URL",
    "COUNTRY",
    "CLIENT_ID",
    "CLIENT_SECRET",
    "MERCHANT_KEY",
    "WEBHOOK_SECRET",
)
_PAY_TOKEN = re.compile(r"[A-Za-z0-9._:=+/-]{1,255}")
_COUNTRY = re.compile(r"[a-z]{2,10}")
_DIGITS = re.compile(r"[0-9]{1,19}")
_MAX_URL = 500


def _setting(name: str) -> str:
    return str(getattr(settings, f"ORANGE_MONEY_{name}", "") or "").strip()


def _integer(value: Any) -> int | None:
    """Entier exact ou chaîne de chiffres ; rien n'est arrondi ni deviné."""
    if isinstance(value, str) and _DIGITS.fullmatch(value):
        return int(value)
    return value if type(value) is int else None


class OrangeMoneyProvider:
    operator = "orange_money"

    def __init__(self) -> None:
        self._base_url = _setting("BASE_URL").rstrip("/")
        self._country = _setting("COUNTRY")
        self._client = (_setting("CLIENT_ID"), _setting("CLIENT_SECRET"))
        self._merchant_key = _setting("MERCHANT_KEY")
        self._secret = _setting("WEBHOOK_SECRET").encode()
        self._currency = _setting("CURRENCY") or "GNF"  # « OUV » en bac à sable
        self._timeout = (
            float(getattr(settings, "ORANGE_MONEY_CONNECT_TIMEOUT", 3.0)),
            float(getattr(settings, "ORANGE_MONEY_READ_TIMEOUT", 8.0)),
        )
        self.allowed_networks = tuple(getattr(settings, "ORANGE_MONEY_ALLOWED_IPS", ()))

    @staticmethod
    def is_configured() -> bool:
        schemes = ("https://", "http://") if settings.DEBUG else ("https://",)
        return (
            all(_setting(name) for name in REQUIRED_SETTINGS)
            and _setting("BASE_URL").startswith(schemes)
            and bool(_COUNTRY.fullmatch(_setting("COUNTRY")))
        )

    # ------------------------------------------------------------------ appels
    def _bearer(self) -> dict[str, str]:
        data = post(
            f"{self._base_url}{TOKEN_PATH}",
            auth=self._client,
            data={"grant_type": "client_credentials"},
            timeout=self._timeout,
        )
        token = data.get("access_token")
        if not isinstance(token, str) or not token.isascii() or not token.isprintable():
            raise ProviderUncertain("invalid_token_response")
        return {"Authorization": f"Bearer {token}"}

    def _call(self, path: str, headers: dict[str, str], body: dict[str, Any]) -> dict[str, Any]:
        url = f"{self._base_url}{path.format(country=self._country)}"
        return post(url, headers=headers, json=body, timeout=self._timeout)

    def initiate(self, request: InitiationRequest) -> InitiationResult:
        try:
            headers = self._bearer()
        except ProviderUncertain:  # la demande de paiement n'est jamais partie
            raise ProviderRejected("token_unavailable") from None
        currency = self._currency if request.currency == "GNF" else request.currency
        data = self._call(
            PAYMENT_PATH,
            headers,
            {
                "merchant_key": self._merchant_key,
                "currency": currency,
                "order_id": request.merchant_reference,
                "amount": request.amount,
                "return_url": request.return_url,
                "cancel_url": request.cancel_url,
                "notif_url": request.notification_url,
                "lang": "fr",
                "reference": MERCHANT_LABEL,
            },
        )
        token, page = data.get("pay_token"), data.get("payment_url")
        if not (
            isinstance(token, str)
            and _PAY_TOKEN.fullmatch(token)
            and isinstance(page, str)
            and len(page) <= _MAX_URL
            and urlsplit(page).scheme == "https"
        ):
            raise ProviderUncertain("invalid_response")
        return InitiationResult(reference=token, payment_url=page)

    def can_query(self, initiation_reference: str) -> bool:
        return bool(initiation_reference)  # le statut exige le `pay_token`

    def query_status(
        self, *, merchant_reference: str, amount: int, initiation_reference: str
    ) -> PaymentReport:
        body = {"order_id": merchant_reference, "amount": amount, "pay_token": initiation_reference}
        try:
            data = self._call(STATUS_PATH, self._bearer(), body)
        except ProviderRejected:  # un refus de l'interrogation ne dit rien du paiement
            raise ProviderUncertain("status_refused") from None
        status = data.get("status")
        if not isinstance(status, str) or data.get("order_id", merchant_reference) != (
            merchant_reference
        ):
            raise ProviderUncertain("invalid_response")
        return self._report(status, data, merchant_reference)

    # ------------------------------------------------------------------ notification
    def read_webhook(self, body: bytes, headers: Mapping[str, str]) -> PaymentReport:
        expected = hmac.new(self._secret, body, hashlib.sha256).hexdigest()
        received = headers.get(SIGNATURE_HEADER, "").strip().lower()
        if not hmac.compare_digest(expected.encode(), received.encode("utf-8", "replace")):
            raise WebhookSignatureError("signature")
        try:
            data = json.loads(body)
        except (ValueError, RecursionError):
            data = None
        if not isinstance(data, dict):
            raise WebhookUnreadableError("body")
        reference, status = data.get("order_id"), data.get("status")
        if not isinstance(reference, str) or not isinstance(status, str):
            raise WebhookUnreadableError("fields")
        return self._report(status, data, reference)

    def _report(
        self, status: str, data: Mapping[str, Any], merchant_reference: str
    ) -> PaymentReport:
        # Seuls ces champs sont lus : un numéro présent dans le message n'est jamais repris.
        transaction = data.get("txnid")
        currency = data.get("currency")
        currency = currency if isinstance(currency, str) else ""
        return PaymentReport(
            state=STATES.get(status.upper(), PaymentState.UNKNOWN),
            transaction_reference=transaction if isinstance(transaction, str) else "",
            amount=_integer(data.get("amount")),
            currency="GNF" if currency == self._currency else currency,
            merchant_reference=merchant_reference,
        )
