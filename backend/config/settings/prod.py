from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403
from .base import env

DEBUG = False
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS")
SECURE_SSL_REDIRECT = env.bool("DJANGO_SECURE_SSL_REDIRECT", default=True)
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 31536000
SECURE_CONTENT_TYPE_NOSNIFF = True
API_DOCS_ENABLED = False
# Les sondes et /metrics sont appelées en HTTP clair depuis le réseau interne.
SECURE_REDIRECT_EXEMPT = [r"^health/", r"^metrics$"]

# /metrics : par défaut, boucle locale uniquement. Renseigner le réseau du scraper Prometheus
# (ex. METRICS_ALLOWED_NETWORKS=10.20.0.0/16) ; ne jamais exposer /metrics sur l'ingress public.
METRICS_ENABLED = env.bool("METRICS_ENABLED", default=True)
METRICS_ALLOWED_NETWORKS = [
    network.strip()
    for network in env.list("METRICS_ALLOWED_NETWORKS", default=["127.0.0.1/32", "::1/128"])
]

# Fournisseur SMS : valeur explicite obligatoire (pas de défaut), et jamais un fournisseur
# non réel (fichier local, mémoire) : un OTP qui ne part pas en SMS bloquerait tous les comptes.
SMS_SENDER = env("SMS_SENDER")
if SMS_SENDER in {
    "apps.core.sms_providers.DevFileSmsSender",
    "apps.core.sms_providers.InMemorySmsSender",
}:
    raise ImproperlyConfigured("SMS_SENDER ne peut pas être un fournisseur de développement.")
