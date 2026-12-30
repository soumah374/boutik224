"""Faux MTN MoMo : configuration de test (valeurs factices), réponses et rappels."""

import json

import responses

from apps.payments.models import PaymentOrder

BASE = "https://momo.example.test"
TOKEN_URL = f"{BASE}/collection/token/"
REQUEST_URL = f"{BASE}/collection/v1_0/requesttopay"
PAYER = "+224664900111"
SETTINGS = {
    "MTN_MOMO_BASE_URL": BASE,
    "MTN_MOMO_TARGET_ENVIRONMENT": "mtnfactice",
    "MTN_MOMO_API_USER": "utilisateur-factice",
    "MTN_MOMO_API_KEY": "cle-api-factice",
    "MTN_MOMO_SUBSCRIPTION_KEY": "abonnement-factice",
}


def configure(settings):
    for name, value in SETTINGS.items():
        setattr(settings, name, value)


def mock_token(mock):
    body = {"access_token": "jeton-factice", "token_type": "access_token", "expires_in": 3600}
    mock.add(responses.POST, TOKEN_URL, json=body)


def mock_request(mock, **kwargs):
    mock_token(mock)
    mock.add(responses.POST, REQUEST_URL, **(kwargs or {"status": 202, "body": b""}))


def report(order, status="SUCCESSFUL", **changes) -> dict:
    data = {
        "financialTransactionId": "363440463",
        "externalId": f"BTK-{order.pk}",
        "amount": str(order.amount),
        "currency": "GNF",
        "payer": {"partyIdType": "MSISDN", "partyId": PAYER[1:]},
        "status": status,
        **changes,
    }
    return {name: value for name, value in data.items() if value is not None}


def mock_status(mock, order, status="SUCCESSFUL", **changes):
    mock_token(mock)
    url = f"{REQUEST_URL}/{reference_of(order)}"
    mock.add(responses.GET, url, json=report(order, status, **changes))


def reference_of(order) -> str:
    return PaymentOrder.objects.get(pk=order.pk).initiation_reference


def callback_path(reference: str) -> str:
    return f"/api/v1/payments/webhooks/mtn_momo/{reference}/"


def deliver(client, reference: str, body: dict | bytes, method="PUT", **meta):
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    path = callback_path(reference)
    return client.generic(method, path, raw, content_type="application/json", **meta)
