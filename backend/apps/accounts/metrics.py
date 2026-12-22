"""Métriques Prometheus du module accounts (aucun numéro, IP ni code dans les étiquettes)."""

from prometheus_client import Counter

QUOTA_REACHED = Counter(
    "boutik_quota_reached_total",
    "Demandes refusées parce qu'un quota est atteint (429), par type de quota.",
    ["scope"],
)
OTP_SMS_FAILED = Counter(
    "boutik_otp_sms_failed_total",
    "SMS de code OTP abandonnés après épuisement des essais.",
)
OTP_ENQUEUE_FAILED = Counter(
    "boutik_otp_enqueue_failed_total",
    "Demandes de code refusées (503) car le message d'envoi n'a pas pu être publié.",
)
