"""Faux Orange Money : configuration de test (valeurs factices), réponses et notifications."""

import json

import responses

BASE = "https://orange.example.test"
TOKEN_URL = f"{BASE}/oauth/v3/token"
PAYMENT_URL = f"{BASE}/orange-money-webpay/dev/v1/webpayment"
STATUS_URL = f"{BASE}/orange-money-webpay/dev/v1/transactionstatus"
NOTIF_TOKEN = "notif-factice-0123456789abcdef"
PAY_TOKEN = "PAYTOKEN1"
PAY_PAGE = "https://pay.orange.example.test/p/abc123"
SETTINGS = {
    "ORANGE_MONEY_BASE_URL": BASE,
    "ORANGE_MONEY_COUNTRY": "dev",
    "ORANGE_MONEY_CLIENT_ID": "client-id-factice",
    "ORANGE_MONEY_CLIENT_SECRET": "client-secret-factice",
    "ORANGE_MONEY_MERCHANT_KEY": "merchant-key-factice",
}


def configure(settings):
    for name, value in SETTINGS.items():
        setattr(settings, name, value)


def mock_token(mock):
    mock.add(responses.POST, TOKEN_URL, json={"access_token": "jeton-factice", "expires_in": 3600})


def initiation(pay_token=PAY_TOKEN, notif_token=NOTIF_TOKEN):
    return {"pay_token": pay_token, "payment_url": PAY_PAGE, "notif_token": notif_token}


def webhook_path(order, operator="orange_money"):
    return f"/api/v1/payments/webhooks/{operator}/BTK-{order.pk}/"


def mock_initiation(mock, pay_token=PAY_TOKEN, **kwargs):
    mock_token(mock)
    body = {"status": 201, **initiation(pay_token)}
    mock.add(responses.POST, PAYMENT_URL, **(kwargs or {"status": 201, "json": body}))


def mock_status(mock, order, status="SUCCESS", txnid="MP1.2.A3", **extra):
    mock_token(mock)
    body = {"status": status, "order_id": f"BTK-{order.pk}", "txnid": txnid, **extra}
    mock.add(responses.POST, STATUS_URL, json=body)


def notification(status="SUCCESS", token=NOTIF_TOKEN, **fields) -> bytes:
    """Forme minimale publiée : statut et jeton ; montant, devise, référence facultatifs."""
    data = {"status": status, "notif_token": token, **fields}
    return json.dumps({k: v for k, v in data.items() if v is not None}).encode()


def deliver(client, order, body: bytes | None = None, path: str = "", **meta):
    return client.generic(
        "POST",
        path or webhook_path(order),
        notification() if body is None else body,
        content_type="application/json",
        **meta,
    )
