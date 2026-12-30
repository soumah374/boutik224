"""Orange Money « Web Payment ».

AVERTISSEMENT : ni documentation contractuelle ni compte de test n'ont été consultés. Les chemins,
champs et statuts reprennent des guides publics d'intégrateurs qui concordent : notification sans
signature, authentifiée par le `notif_token` remis au lancement, puis statut à vérifier par
`pay_token`. Tout le protocole est dans ce fichier. Points à confirmer : docs/handoffs/BE-046.md.
"""

from __future__ import annotations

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
    ProviderOrderRefused,
    ProviderRejected,
    ProviderUncertain,
    WebhookUnreadableError,
    post,
    status_refusal,
)

TOKEN_PATH = "/oauth/v3/token"  # noqa: S105  # nosec B105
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
)
_PAY_TOKEN = re.compile(r"[A-Za-z0-9._:=+/-]{1,255}")
_NOTIF_TOKEN = re.compile(r"[A-Za-z0-9._:=+/-]{16,255}")  # trop court : devinable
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


def _is_page(value: Any) -> bool:
    if not isinstance(value, str) or len(value) > _MAX_URL:
        return False
    try:
        parts = urlsplit(value)
    except ValueError:  # adresse mal formée
        return False
    return parts.scheme == "https" and bool(parts.hostname)


def _text(data: Mapping[str, Any], name: str) -> str:
    value = data.get(name)
    return value if isinstance(value, str) else ""


class OrangeMoneyProvider:
    operator = "orange_money"
    uses_notification_token = True
    needs_payer_phone = False

    def __init__(self) -> None:
        self._base_url = _setting("BASE_URL").rstrip("/")
        self._country = _setting("COUNTRY")
        self._client = (_setting("CLIENT_ID"), _setting("CLIENT_SECRET"))
        self._merchant_key = _setting("MERCHANT_KEY")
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

    def new_initiation_reference(self) -> str:
        return ""  # Orange rend le `pay_token`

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
        notification = data.get("notif_token")
        if not (
            isinstance(token, str)
            and _PAY_TOKEN.fullmatch(token)
            and isinstance(notification, str)
            and _NOTIF_TOKEN.fullmatch(notification)
            and isinstance(page, str)
            and _is_page(page)
        ):
            raise ProviderUncertain("invalid_response")
        return InitiationResult(reference=token, payment_url=page, notification_token=notification)

    def query_status(
        self, *, merchant_reference: str, amount: int, initiation_reference: str
    ) -> PaymentReport:
        body = {"order_id": merchant_reference, "amount": amount, "pay_token": initiation_reference}
        try:
            headers = self._bearer()
        except ProviderRejected:
            raise ProviderUncertain("token_unavailable") from None
        try:
            data = self._call(STATUS_PATH, headers, body)
        except ProviderRejected as exc:
            raise status_refusal(exc) from None
        status = data.get("status")
        # Notre référence doit revenir : sans montant ni devise, c'est ce qui lie la réponse.
        if not isinstance(status, str) or data.get("order_id") != merchant_reference:
            raise ProviderOrderRefused("invalid_response")
        return self._report(status, data, merchant_reference)

    # ------------------------------------------------------------------ notification
    def read_webhook(self, body: bytes, headers: Mapping[str, str]) -> PaymentReport:
        try:
            data = json.loads(body)
        except (ValueError, RecursionError):
            data = None
        if not isinstance(data, dict) or not isinstance(data.get("status"), str):
            raise WebhookUnreadableError("body")
        return self._report(data["status"], data, _text(data, "order_id"))

    def _report(
        self, status: str, data: Mapping[str, Any], merchant_reference: str
    ) -> PaymentReport:
        # Seuls ces champs sont lus : un numéro présent dans le message n'est jamais repris.
        # Absent : None ou vide. Présent mais illisible : valeur forcément fausse (-1, « ? »).
        amount, currency = data.get("amount"), data.get("currency")
        if amount is not None:
            read = _integer(amount)
            amount = -1 if read is None else read
        if currency is None:
            currency = ""
        elif not isinstance(currency, str) or not currency:
            currency = "?"
        return PaymentReport(
            state=STATES.get(status.upper(), PaymentState.UNKNOWN),
            transaction_reference=_text(data, "txnid"),
            amount=amount,
            currency="GNF" if currency == self._currency else currency,
            merchant_reference=merchant_reference,
            notification_token=_text(data, "notif_token"),
        )
