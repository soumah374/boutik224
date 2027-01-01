from django.core.exceptions import ImproperlyConfigured

from apps.shops.qr import validate_public_base_url

from .base import *  # noqa: F403
from .base import (
    BLIND_INDEX_KEY,
    FCM_CLIENT_EMAIL,
    FCM_PRIVATE_KEY,
    FCM_PROJECT_ID,
    FIELD_ENCRYPTION_KEYS,
    JWT_SIGNING_KEY,
    MTN_MOMO_ALLOWED_IPS,
    MTN_MOMO_CURRENCY,
    MTN_MOMO_SANDBOX,
    MTN_MOMO_TARGET_ENVIRONMENT,
    ORANGE_MONEY_ALLOWED_IPS,
    ORANGE_MONEY_COUNTRY,
    ORANGE_MONEY_CURRENCY,
    ORANGE_MONEY_SANDBOX,
    OTP_HASH_KEY,
    PAYMENT_RETURN_URL,
    PUBLIC_BASE_URL,
    SECRET_KEY,
    SHOP_QR_SIGNING_KEY,
    SMS_ALLOW_NO_PROVIDER,
    env,
)
from .prod_checks import (
    EMAIL_SETTINGS,
    validate_allowed_hosts,
    validate_email,
    validate_fcm,
    validate_networks,
    validate_payment_provider,
    validate_production_keys,
    validate_real_money,
    validate_return_url,
    validate_trusted_proxy_count,
)

DEBUG = False  # jamais lu depuis l'environnement ; verrouillé par un test
OTP_DEV_LOG_FILE = ""  # codes OTP en clair : jamais en production, quel que soit l'environnement
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS")
validate_allowed_hosts(ALLOWED_HOSTS)

# Clés : longueur, entropie, ni clé de dev/test ni gabarit, toutes distinctes (BE-001-a).
validate_production_keys(
    SECRET_KEY,
    {
        "BLIND_INDEX_KEY": BLIND_INDEX_KEY,
        "OTP_HASH_KEY": OTP_HASH_KEY,
        "JWT_SIGNING_KEY": JWT_SIGNING_KEY,
        "SHOP_QR_SIGNING_KEY": SHOP_QR_SIGNING_KEY,
    },
    FIELD_ENCRYPTION_KEYS,
)

# Push (BE-061) : facultatif, mais jamais à moitié configuré.
validate_fcm(FCM_PROJECT_ID, FCM_CLIENT_EMAIL, FCM_PRIVATE_KEY)

# Reverse-proxies de confiance : choix EXPLICITE en production (sans valeur par défaut). Avec 0
# derrière un ingress, tous les clients partagent l'adresse du proxy, donc les mêmes quotas par IP ;
# trop élevé, X-Forwarded-For devient falsifiable.
TRUSTED_PROXY_COUNT = validate_trusted_proxy_count(env("TRUSTED_PROXY_COUNT"))
SECURE_SSL_REDIRECT = env.bool("DJANGO_SECURE_SSL_REDIRECT", default=True)
validate_public_base_url(str(PUBLIC_BASE_URL), require_https=True)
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

# Fournisseurs SMS (BE-014) : liste explicite obligatoire, uniquement des fournisseurs réels
# (jamais dev_file ni memory : un OTP qui ne part pas bloquerait tous les comptes), avec la
# configuration complète de chacun (URL https, clé d'API, expéditeur). Les valeurs elles-mêmes
# sont lues par base.py ; ici on ne fait que les exiger (les messages ne citent que le NOM).
# Exception (BE-014-b), sur choix EXPLICITE `SMS_ALLOW_NO_PROVIDER=true` : démarrer sans AUCUN
# fournisseur (connexion par les codes générés depuis l'admin). Un fournisseur déclaré reste
# contrôlé de la même façon.
_REAL_SMS_PROVIDERS = {"aggregator", "operator"}
_declared = (
    env.list("SMS_PROVIDERS", default=[]) if SMS_ALLOW_NO_PROVIDER else env.list("SMS_PROVIDERS")
)
SMS_PROVIDERS = [name.strip() for name in _declared if name.strip()]
if not SMS_PROVIDERS and not SMS_ALLOW_NO_PROVIDER:
    raise ImproperlyConfigured("SMS_PROVIDERS doit lister au moins un fournisseur SMS réel.")
_unsupported = [name for name in SMS_PROVIDERS if name not in _REAL_SMS_PROVIDERS]
if _unsupported:
    raise ImproperlyConfigured(
        f"SMS_PROVIDERS : fournisseur non réel ou inconnu ({', '.join(_unsupported)}) ; "
        f"valeurs acceptées en production : {', '.join(sorted(_REAL_SMS_PROVIDERS))}."
    )
for _name in SMS_PROVIDERS:
    _prefix = f"SMS_{_name.upper()}"
    _base_url = env(f"{_prefix}_BASE_URL")
    env(f"{_prefix}_API_KEY")
    env(f"{_prefix}_SENDER_ID")
    if not _base_url.startswith("https://"):
        raise ImproperlyConfigured(f"{_prefix}_BASE_URL doit commencer par https://.")

# E-mails (BE-014-a) : facultatif, mais jamais à moitié configuré ni en clair.
validate_email(
    {name: env(name, default="") for name in EMAIL_SETTINGS},
    env("EMAIL_SMTP_SECURITY", default="starttls"),
)

# Médias (BE-021) : configuration S3 complète obligatoire, en https, avec de vraies clés (jamais les
# clés de développement du compose). Les messages ne citent que le NOM des variables.
for _name in ("S3_BUCKET", "S3_REGION", "S3_ACCESS_KEY_ID", "S3_SECRET_ACCESS_KEY"):
    env(_name)
for _name in ("S3_ACCESS_KEY_ID", "S3_SECRET_ACCESS_KEY"):
    if env(_name).startswith("dev-only"):
        raise ImproperlyConfigured(f"{_name} : clé de développement interdite en production.")
if env("S3_ADDRESSING_STYLE", default="auto") not in {"auto", "path", "virtual"}:
    raise ImproperlyConfigured("S3_ADDRESSING_STYLE doit valoir auto, path ou virtual.")
for _name in ("S3_ENDPOINT_URL", "S3_PUBLIC_ENDPOINT_URL"):
    _url = env(_name, default="")
    if _url and not _url.startswith("https://"):
        raise ImproperlyConfigured(f"{_name} doit commencer par https://.")
if not env("MEDIA_PUBLIC_BASE_URL").startswith("https://"):
    raise ImproperlyConfigured("MEDIA_PUBLIC_BASE_URL doit commencer par https://.")

# Paiements (BE-046) : un opérateur est absent ou complètement configuré.
validate_payment_provider(
    "ORANGE_MONEY",
    {
        name: env(f"ORANGE_MONEY_{name}", default="").strip()
        for name in (
            "BASE_URL",
            "COUNTRY",
            "CLIENT_ID",
            "CLIENT_SECRET",
            "MERCHANT_KEY",
        )
    },
)
validate_real_money(
    "ORANGE_MONEY",
    country=ORANGE_MONEY_COUNTRY.strip(),
    currency=ORANGE_MONEY_CURRENCY.strip() or "GNF",
    sandbox=ORANGE_MONEY_SANDBOX,
)
validate_networks("ORANGE_MONEY_ALLOWED_IPS", ORANGE_MONEY_ALLOWED_IPS)
validate_payment_provider(
    "MTN_MOMO",
    {
        name: env(f"MTN_MOMO_{name}", default="").strip()
        for name in ("BASE_URL", "TARGET_ENVIRONMENT", "API_USER", "API_KEY", "SUBSCRIPTION_KEY")
    },
)
validate_real_money(
    "MTN_MOMO",
    country=MTN_MOMO_TARGET_ENVIRONMENT.strip().lower(),
    currency=MTN_MOMO_CURRENCY.strip() or "GNF",
    sandbox=MTN_MOMO_SANDBOX,
    country_setting="TARGET_ENVIRONMENT",
    test_country="sandbox",
)
validate_networks("MTN_MOMO_ALLOWED_IPS", MTN_MOMO_ALLOWED_IPS)
validate_return_url("PAYMENT_RETURN_URL", str(PAYMENT_RETURN_URL))
