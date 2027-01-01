from .base import *  # noqa: F403
from .base import BASE_DIR, env

DEBUG = True
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1", "[::1]"])
API_DOCS_ENABLED = True

# En dev, /metrics est lisible depuis l'hôte via le réseau Docker.
METRICS_ALLOWED_NETWORKS = env.list(
    "METRICS_ALLOWED_NETWORKS",
    default=["127.0.0.1/32", "::1/128", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"],
)

# Codes OTP lisibles en local (backend/logs/otp.log, ignoré par git). Valeur vide = désactivé.
OTP_DEV_LOG_FILE = env("OTP_DEV_LOG_FILE", default=str(BASE_DIR / "logs" / "otp.log"))

# E-mails écrits dans un fichier local (jamais envoyés). EMAIL_PROVIDER vide = canal éteint.
EMAIL_PROVIDER = env("EMAIL_PROVIDER", default="dev_file")
