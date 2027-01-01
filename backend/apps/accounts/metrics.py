"""Métriques Prometheus du module accounts (aucun numéro, IP ni code dans les étiquettes)."""

from prometheus_client import Counter

QUOTA_REACHED = Counter(
    "boutik_quota_reached_total",
    "Demandes refusées parce qu'un quota est atteint (429), par type de quota.",
    ["scope"],
)
REFRESH_REPLAY_ACCEPTED = Counter(
    "boutik_refresh_replay_accepted_total",
    "Renouvellements acceptés avec le dernier jeton remplacé (délai de grâce).",
)
REFRESH_REUSE_DETECTED = Counter(
    "boutik_refresh_reuse_detected_total",
    "Réutilisations d'un jeton remplacé détectées (appareil révoqué).",
)
OTP_SMS_FAILED = Counter(
    "boutik_otp_sms_failed_total",
    "SMS de code OTP abandonnés après épuisement des essais.",
)
OTP_ENQUEUE_FAILED = Counter(
    "boutik_otp_enqueue_failed_total",
    "Demandes de code refusées (503) car le message d'envoi n'a pas pu être publié.",
)
OTP_EMAIL_FAILED = Counter(
    "boutik_otp_email_failed_total",
    "E-mails de code abandonnés après épuisement des essais.",
)

OTP_FALLBACK = Counter(
    "boutik_otp_fallback_total",
    "Codes repartis par SMS, rien n'étant parti à temps (worker des codes muet ou en retard).",
)
# La série existe dès le démarrage : sans elle, `increase()` manquerait le premier dépassement.
QUOTA_REACHED.labels(scope="email_global")
