"""Métriques Prometheus des paiements (aucune référence ni donnée personnelle en étiquette)."""

from prometheus_client import Counter

WEBHOOKS = Counter(
    "boutik_payment_webhook_total",
    "Notifications d'opérateur reçues, par résultat (`accepted` ou code de refus).",
    ["operator", "outcome"],
)
ANOMALIES = Counter(
    "boutik_payment_anomaly_total",
    "Confirmations refusées avec argent peut-être débité, par nature.",
    ["kind"],
)
