"""Faux Orange Money : configuration de test (valeurs factices), réponses et notifications."""

import hashlib
import hmac
import json

import responses

BASE = "https://orange.example.test"
TOKEN_URL = f"{BASE}/oauth/v3/token"
PAYMENT_URL = f"{BASE}/orange-money-webpay/dev/v1/webpayment"
STATUS_URL = f"{BASE}/orange-money-webpay/dev/v1/transactionstatus"
WEBHOOK_PATH = "/api/v1/payments/webhooks/orange_money/"
SECRET = "test-webhook-secret-0123456789abcdef"
PAY_PAGE = "https://pay.orange.example.test/p/abc123"
SETTINGS = {
    "ORANGE_MONEY_BASE_URL": BASE,
    "ORANGE_MONEY_COUNTRY": "dev",
    "ORANGE_MONEY_CLIENT_ID": "client-id-factice",
    "ORANGE_MONEY_CLIENT_SECRET": "client-secret-factice",
    "ORANGE_MONEY_MERCHANT_KEY": "merchant-key-factice",
    "ORANGE_MONEY_WEBHOOK_SECRET": SECRET,
}


def configure(settings):
    for name, value in SETTINGS.items():
        setattr(settings, name, value)


def mock_token(mock):
    mock.add(responses.POST, TOKEN_URL, json={"access_token": "jeton-factice", "expires_in": 3600})


def mock_initiation(mock, pay_token="PAYTOKEN1", **kwargs):  # noqa: S107
    mock_token(mock)
    body = {"status": 201, "pay_token": pay_token, "payment_url": PAY_PAGE, "notif_token": "n1"}
    mock.add(responses.POST, PAYMENT_URL, **(kwargs or {"status": 201, "json": body}))


def mock_status(mock, order, status="SUCCESS", txnid="MP1.2.A3", **extra):
    mock_token(mock)
    body = {"status": status, "order_id": f"BTK-{order.pk}", "txnid": txnid, **extra}
    mock.add(responses.POST, STATUS_URL, json=body)


def signature(body: bytes, secret: str = SECRET) -> str:
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def notification(order, status="SUCCESS", txnid="MP1.2.A3", **changes) -> bytes:
    data = {
        "order_id": f"BTK-{order.pk}",
        "status": status,
        "txnid": txnid,
        "amount": order.amount,
        "currency": "GNF",
        **changes,
    }
    return json.dumps({k: v for k, v in data.items() if v is not None}).encode()


def deliver(client, body: bytes, signed: str | None = None, **meta):
    return client.generic(
        "POST",
        WEBHOOK_PATH,
        body,
        content_type="application/json",
        HTTP_X_ORANGE_SIGNATURE=signature(body) if signed is None else signed,
        **meta,
    )
