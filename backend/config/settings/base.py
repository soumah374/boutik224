"""Réglages communs. Toute valeur sensible vient de l'environnement."""

import tempfile
from datetime import timedelta
from pathlib import Path

import environ
from celery.schedules import crontab
from kombu import Exchange, Queue

from .database import connection_options
from .prod_checks import (
    parse_sms_prices,
    validate_int_range,
    validate_legal_versions,
    validate_trusted_proxy_count,
)

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()
environ.Env.read_env(BASE_DIR / ".env", overwrite=False)

SECRET_KEY = env("DJANGO_SECRET_KEY")

# Chiffrement des données personnelles au repos (voir apps/core/crypto.py). Sans valeur par
# défaut : le démarrage échoue si absentes (ImproperlyConfigured). La première clé chiffre,
# toutes déchiffrent (rotation). BLIND_INDEX_KEY est distincte et ne tourne pas à chaud.
FIELD_ENCRYPTION_KEYS = env.list("FIELD_ENCRYPTION_KEYS")
BLIND_INDEX_KEY = env("BLIND_INDEX_KEY")
DEBUG = False
ALLOWED_HOSTS: list[str] = env.list("DJANGO_ALLOWED_HOSTS", default=[])

# /metrics (Prometheus) : accès limité à ces réseaux (adresse TCP du pair, jamais X-Forwarded-For).
METRICS_ENABLED = env.bool("METRICS_ENABLED", default=True)
METRICS_ALLOWED_NETWORKS: list[str] = env.list(
    "METRICS_ALLOWED_NETWORKS", default=["127.0.0.1/32", "::1/128"]
)

# QR code et lien court des vitrines (BE-023). SHOP_QR_SIGNING_KEY : clé HMAC dédiée (>= 32
# caractères, distincte des autres clés), OBLIGATOIRE, sans valeur par défaut. PUBLIC_BASE_URL :
# URL publique (schéma + hôte, sans slash final) qui sert /s/<code>/ et /q/<jeton>/ ; OBLIGATOIRE,
# jamais déduite de l'en-tête Host. Quota par IP des liens publics (fail-open si Redis tombe).
SHOP_QR_SIGNING_KEY = env("SHOP_QR_SIGNING_KEY")
PUBLIC_BASE_URL = env("PUBLIC_BASE_URL")
# Fréquentation (BE-031), au-delà : non compté. Nouvelles vues et nouveaux clics par adresse et par
# heure ; visiteurs anonymes par adresse, par jour, pour un même compteur d'une même vitrine.
SHOP_AUDIENCE_IP_LIMIT = env.int("SHOP_AUDIENCE_IP_LIMIT", default=300)
SHOP_AUDIENCE_ADDRESS_DAILY_LIMIT = env.int("SHOP_AUDIENCE_ADDRESS_DAILY_LIMIT", default=50)
# BE-068 : créations de vitrine demandées par personne, échecs compris.
SHOP_CREATE_LIMIT = validate_int_range(
    "SHOP_CREATE_LIMIT", env("SHOP_CREATE_LIMIT", default="10"), 1, 1000
)
SHOP_CREATE_WINDOW_SECONDS = validate_int_range(
    "SHOP_CREATE_WINDOW_SECONDS", env("SHOP_CREATE_WINDOW_SECONDS", default="3600"), 60, 86_400
)
# BE-075 : versions publiées des textes (AAAA-MM-JJ, au besoin suivie de .1 à .99). Vides : rien
# n'est demandé ni enregistré. `*_REQUIRED_VERSION` : dernière version qui exige un nouvel accord.
_LEGAL_VERSIONS = {
    name: env(name, default="")
    for name in (
        "LEGAL_TERMS_VERSION",
        "LEGAL_TERMS_REQUIRED_VERSION",
        "LEGAL_PRIVACY_VERSION",
        "LEGAL_PRIVACY_REQUIRED_VERSION",
        "LEGAL_PUBLIC_PROFILE_VERSION",
    )
}
validate_legal_versions(_LEGAL_VERSIONS)
LEGAL_TERMS_VERSION = _LEGAL_VERSIONS["LEGAL_TERMS_VERSION"]
LEGAL_TERMS_REQUIRED_VERSION = _LEGAL_VERSIONS["LEGAL_TERMS_REQUIRED_VERSION"]
LEGAL_PRIVACY_VERSION = _LEGAL_VERSIONS["LEGAL_PRIVACY_VERSION"]
LEGAL_PRIVACY_REQUIRED_VERSION = _LEGAL_VERSIONS["LEGAL_PRIVACY_REQUIRED_VERSION"]
LEGAL_PUBLIC_PROFILE_VERSION = _LEGAL_VERSIONS["LEGAL_PUBLIC_PROFILE_VERSION"]
# Enregistrements d'accord demandés par personne sur la fenêtre, rejeux compris.
LEGAL_ACCEPTANCE_LIMIT = validate_int_range(
    "LEGAL_ACCEPTANCE_LIMIT", env("LEGAL_ACCEPTANCE_LIMIT", default="20"), 1, 1000
)
LEGAL_ACCEPTANCE_WINDOW_SECONDS = validate_int_range(
    "LEGAL_ACCEPTANCE_WINDOW_SECONDS",
    env("LEGAL_ACCEPTANCE_WINDOW_SECONDS", default="3600"),
    60,
    86_400,
)
SHOP_LINK_IP_LIMIT = env.int("SHOP_LINK_IP_LIMIT", default=120)
SHOP_LINK_IP_WINDOW_SECONDS = env.int("SHOP_LINK_IP_WINDOW_SECONDS", default=60)
# Ambassadeurs (BE-064) : essais de saisie d'un code, par compte et par IP.
AMBASSADOR_CODE_LIMIT = env.int("AMBASSADOR_CODE_LIMIT", default=10)
AMBASSADOR_CODE_WINDOW_SECONDS = env.int("AMBASSADOR_CODE_WINDOW_SECONDS", default=3600)
# BE-064-a : visites refusées pour distance, par inscription.
AMBASSADOR_VISIT_REFUSAL_LIMIT = env.int("AMBASSADOR_VISIT_REFUSAL_LIMIT", default=5)
AMBASSADOR_VISIT_REFUSAL_WINDOW_SECONDS = env.int(
    "AMBASSADOR_VISIT_REFUSAL_WINDOW_SECONDS", default=86400
)

# Dossiers de métriques d'AUTRES services lus par /metrics (ex. celui du worker Celery, monté en
# lecture seule). Utile seulement en mode multiprocess (PROMETHEUS_MULTIPROC_DIR défini).
METRICS_EXTRA_MULTIPROC_DIRS: list[str] = [
    path.strip() for path in env.list("METRICS_EXTRA_MULTIPROC_DIRS", default=[]) if path.strip()
]

# Délai maximal (secondes) de chaque contrôle de /health/ready/.
HEALTH_CHECK_TIMEOUT = env.float("HEALTH_CHECK_TIMEOUT", default=2.0)

LOCAL_APPS = [
    "apps.accounts",
    "apps.shops",
    "apps.listings",
    "apps.search",
    "apps.trust",
    "apps.loyalty",
    "apps.campaigns",
    "apps.payments",
    "apps.ambassadors",
    "apps.backoffice",
    "apps.core",
    "apps.referentials",
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.gis",
    "django.contrib.postgres",
    "django_prometheus",
    "rest_framework",
    "drf_spectacular",
    *LOCAL_APPS,
]

MIDDLEWARE = [
    "django_prometheus.middleware.PrometheusBeforeMiddleware",
    "apps.core.middleware.RequestIdMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django_prometheus.middleware.PrometheusAfterMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

_DATABASE = env.db_url("DATABASE_URL", engine="django_prometheus.db.backends.postgis")
DATABASES = {
    "default": {
        **_DATABASE,
        "ATOMIC_REQUESTS": False,
        "OPTIONS": connection_options(
            _DATABASE.get("OPTIONS", {}),
            connect_timeout=env.int("DATABASE_CONNECT_TIMEOUT", default=5),
        ),
    }
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_USER_MODEL = "accounts.User"
# User.phone est chiffré (non déterministe) donc non `unique` ; l'unicité est portée par
# User.phone_hash (UNIQUE en base). Voir apps/accounts/models.py.
SILENCED_SYSTEM_CHECKS = ["auth.E003", "auth.W004"]

REDIS_URL = env("REDIS_URL", default="redis://localhost:6379/0")
# Fabrique du client Redis des quotas et des codes OTP (callable sans argument).
REDIS_CLIENT_FACTORY = env("REDIS_CLIENT_FACTORY", default="apps.core.redis_client.default_factory")

CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": REDIS_URL,
        "OPTIONS": {
            "CLIENT_CLASS": "django_redis.client.DefaultClient",
            "SOCKET_CONNECT_TIMEOUT": 2,
            "SOCKET_TIMEOUT": 2,
        },
    }
}

# --- Codes OTP (POST /api/v1/auth/otp/) ---
# Clé HMAC (>= 32 caractères) du hash des codes : OBLIGATOIRE, distincte des autres clés.
OTP_HASH_KEY = env("OTP_HASH_KEY")
OTP_TTL_SECONDS = env.int("OTP_TTL_SECONDS", default=300)
OTP_MAX_ATTEMPTS = env.int("OTP_MAX_ATTEMPTS", default=3)  # essais par code (vérification)
# Demandes sur un numéro (BE-012-c) : par adresse IP, puis toutes adresses ; quart d'heure et jour.
OTP_PHONE_IP_LIMIT = env.int("OTP_PHONE_IP_LIMIT", default=3)
OTP_PHONE_IP_DAILY_LIMIT = env.int("OTP_PHONE_IP_DAILY_LIMIT", default=10)
OTP_PHONE_LIMIT = env.int("OTP_PHONE_LIMIT", default=9)
OTP_PHONE_DAILY_LIMIT = env.int("OTP_PHONE_DAILY_LIMIT", default=20)
OTP_PHONE_WINDOW_SECONDS = env.int("OTP_PHONE_WINDOW_SECONDS", default=900)
OTP_IP_LIMIT = env.int("OTP_IP_LIMIT", default=10)
OTP_IP_WINDOW_SECONDS = env.int("OTP_IP_WINDOW_SECONDS", default=3600)
# Envoi du SMS en arrière-plan (tâche Celery) : nombre total d'essais (premier compris, avec les
# redélivrances du broker) et attente `base * 2^(essai-1)` en secondes entre deux essais.
OTP_SMS_MAX_ATTEMPTS = env.int("OTP_SMS_MAX_ATTEMPTS", default=3)
OTP_SMS_RETRY_DELAY = env.float("OTP_SMS_RETRY_DELAY", default=5.0)
# Codes par e-mail (BE-014-a) : durée fixe d'une tâche d'envoi (ms), puis délai après lequel le
# code part par SMS si rien n'est parti (secondes ; le code reste valable au moins 60 s ensuite).
OTP_SLOT_MS = validate_int_range("OTP_SLOT_MS", env("OTP_SLOT_MS", default="500"), 100, 5000)
OTP_EMAIL_FALLBACK_SECONDS = validate_int_range(
    "OTP_EMAIL_FALLBACK_SECONDS", env("OTP_EMAIL_FALLBACK_SECONDS", default="60"), 10, 240
)

# Codes générés depuis l'admin (BE-014-b) : quota par membre du staff, à part de celui du numéro.
ADMIN_OTP_LIMIT = env.int("ADMIN_OTP_LIMIT", default=20)
ADMIN_OTP_WINDOW_SECONDS = env.int("ADMIN_OTP_WINDOW_SECONDS", default=3600)
# Recherche d'un compte à suspendre (BE-067) : quota par membre de l'équipe.
ACCOUNT_LOOKUP_LIMIT = env.int("ACCOUNT_LOOKUP_LIMIT", default=100)
ACCOUNT_LOOKUP_WINDOW_SECONDS = env.int("ACCOUNT_LOOKUP_WINDOW_SECONDS", default=3600)
# Essais faux, toutes sources confondues, avant de détruire un code de l'équipe (BE-012-b) ;
# chaque IP n'en a que OTP_MAX_ATTEMPTS.
ADMIN_OTP_CODE_MAX_ATTEMPTS = env.int("ADMIN_OTP_CODE_MAX_ATTEMPTS", default=30)
# Conservation des traces de ces générations, en mois civils (1 à 120) ; purge quotidienne.
ADMIN_OTP_TRACE_RETENTION_MONTHS = env.int("ADMIN_OTP_TRACE_RETENTION_MONTHS", default=12)

# Quotas anti-force-brute de POST /api/v1/auth/verify/ (les 3 essais par code restent la protection
# principale). Seules les tentatives sans connexion réussie restent comptées : plusieurs abonnés
# mobiles partagent souvent une IP. Le premier vaut par IP, le second par IP ET numéro (il empêche
# une même source de détruire sans fin les codes d'un tiers ; 6 = deux codes de 3 essais).
VERIFY_IP_LIMIT = env.int("VERIFY_IP_LIMIT", default=20)
VERIFY_IP_WINDOW_SECONDS = env.int("VERIFY_IP_WINDOW_SECONDS", default=900)
VERIFY_NUMBER_IP_LIMIT = env.int("VERIFY_NUMBER_IP_LIMIT", default=6)
VERIFY_NUMBER_IP_WINDOW_SECONDS = env.int("VERIFY_NUMBER_IP_WINDOW_SECONDS", default=900)
# Quota de rafraîchissement par IP (un appareil rafraîchit au plus toutes les 15 min).
REFRESH_IP_LIMIT = env.int("REFRESH_IP_LIMIT", default=60)
REFRESH_IP_WINDOW_SECONDS = env.int("REFRESH_IP_WINDOW_SECONDS", default=900)
# Délai de grâce (secondes, 0 à 60) pendant lequel le DERNIER jeton de rafraîchissement remplacé
# reste accepté (réponse perdue sur réseau instable). 0 : tout jeton remplacé révoque l'appareil.
REFRESH_REUSE_GRACE_SECONDS = env.int("REFRESH_REUSE_GRACE_SECONDS", default=60)

# Fournisseurs SMS (BE-014) : alias, dans l'ordre de priorité (le premier est le principal ; en cas
# d'erreur temporaire, l'envoi passe au suivant). Alias : aggregator, operator (réels), dev_file
# (fichier local, DEBUG uniquement), memory (tests). prod.py exige au moins un fournisseur réel.
SMS_PROVIDERS = env.list("SMS_PROVIDERS", default=["dev_file"])
# Autorise la PRODUCTION à démarrer sans aucun fournisseur (désactivé par défaut) : aucun SMS ne
# part, POST /auth/otp/ répond 503, et la connexion passe par les codes générés depuis l'admin.
SMS_ALLOW_NO_PROVIDER = env.bool("SMS_ALLOW_NO_PROVIDER", default=False)
# Budget de temps cumulé d'un envoi avec bascule : on ne démarre plus de tentative au-delà.
SMS_FAILOVER_BUDGET_SECONDS = env.float("SMS_FAILOVER_BUDGET_SECONDS", default=15.0)
# Coupe-circuit (Redis) : après N erreurs temporaires dans la fenêtre, le fournisseur est écarté
# pendant la durée de repos. 0 désactive le coupe-circuit.
SMS_CIRCUIT_THRESHOLD = env.int("SMS_CIRCUIT_THRESHOLD", default=5)
SMS_CIRCUIT_WINDOW_SECONDS = env.int("SMS_CIRCUIT_WINDOW_SECONDS", default=60)
SMS_CIRCUIT_COOLDOWN_SECONDS = env.int("SMS_CIRCUIT_COOLDOWN_SECONDS", default=60)
# Prix unitaire d'un SMS en GNF par fournisseur (« aggregator:250,operator:180.5 »), pour le coût
# estimé du tableau de bord (BE-066). Sans prix, le coût d'un fournisseur utilisé est inconnu.
SMS_UNIT_PRICES_GNF = parse_sms_prices(env("SMS_UNIT_PRICES_GNF", default=""))

# Adaptateurs HTTP (contrats HYPOTHÉTIQUES, à caler sur le fournisseur retenu, voir BE-014.md).
# Aucune valeur par défaut pour l'URL, la clé et l'expéditeur : requis dès que l'alias est utilisé.
SMS_AGGREGATOR_BASE_URL = env("SMS_AGGREGATOR_BASE_URL", default="")
SMS_AGGREGATOR_API_KEY = env("SMS_AGGREGATOR_API_KEY", default="")
SMS_AGGREGATOR_SENDER_ID = env("SMS_AGGREGATOR_SENDER_ID", default="")
SMS_AGGREGATOR_CONNECT_TIMEOUT = env.float("SMS_AGGREGATOR_CONNECT_TIMEOUT", default=2.0)
SMS_AGGREGATOR_READ_TIMEOUT = env.float("SMS_AGGREGATOR_READ_TIMEOUT", default=4.0)
SMS_OPERATOR_BASE_URL = env("SMS_OPERATOR_BASE_URL", default="")
SMS_OPERATOR_API_KEY = env("SMS_OPERATOR_API_KEY", default="")
SMS_OPERATOR_SENDER_ID = env("SMS_OPERATOR_SENDER_ID", default="")
SMS_OPERATOR_CONNECT_TIMEOUT = env.float("SMS_OPERATOR_CONNECT_TIMEOUT", default=2.0)
SMS_OPERATOR_READ_TIMEOUT = env.float("SMS_OPERATOR_READ_TIMEOUT", default=4.0)

# Boîte d'envoi du fournisseur de développement (JSON lines, DEBUG uniquement), hors dépôt.
SMS_DEV_OUTBOX_FILE = env(
    "SMS_DEV_OUTBOX_FILE", default=str(Path(tempfile.gettempdir()) / "boutik224-dev-sms.jsonl")
)

# E-mails (BE-014-a). EMAIL_PROVIDER vide : canal éteint (l'API le dit, le reste marche). `smtp`
# en production (prod.py exige alors tous les réglages SMTP), `dev_file` en développement (fichier
# local, jamais d'envoi), `memory` en test.
EMAIL_PROVIDER = env("EMAIL_PROVIDER", default="")
EMAIL_SMTP_HOST = env("EMAIL_SMTP_HOST", default="")
EMAIL_SMTP_PORT = env("EMAIL_SMTP_PORT", default="")
EMAIL_SMTP_USERNAME = env("EMAIL_SMTP_USERNAME", default="")
EMAIL_SMTP_PASSWORD = env("EMAIL_SMTP_PASSWORD", default="")
EMAIL_SMTP_SECURITY = env("EMAIL_SMTP_SECURITY", default="starttls")  # starttls ou tls
EMAIL_SMTP_TIMEOUT = validate_int_range(  # secondes : un serveur muet ne bloque pas un worker
    "EMAIL_SMTP_TIMEOUT", env("EMAIL_SMTP_TIMEOUT", default="5"), 1, 30
)
EMAIL_FROM = env("EMAIL_FROM", default="")  # adresse d'expédition, sans nom d'affichage
EMAIL_DEV_OUTBOX_FILE = env(
    "EMAIL_DEV_OUTBOX_FILE",
    default=str(Path(tempfile.gettempdir()) / "boutik224-dev-email.jsonl"),
)
# Quotas d'envoi, silencieux (la réponse ne change pas), 0 : aucun. Détail : accounts/email_quota.
EMAIL_QUOTAS = {
    # Boîte vérifiée, par jour ; part d'une seule IP ; boîte pas encore vérifiée, par jour.
    "EMAIL_ADDRESS_DAILY_LIMIT": 10,
    "EMAIL_ADDRESS_IP_DAILY_LIMIT": 5,
    "EMAIL_LINK_ADDRESS_DAILY_LIMIT": 5,
    # Demandes d'une IP par heure et par jour ; totaux du jour (connexion, « mon adresse »).
    "EMAIL_IP_HOURLY_LIMIT": 20,
    "EMAIL_IP_DAILY_LIMIT": 50,
    "EMAIL_GLOBAL_DAILY_LIMIT": 5000,
    "EMAIL_ACCOUNT_GLOBAL_DAILY_LIMIT": 1000,
}
globals().update(
    {
        name: validate_int_range(name, env(name, default=str(default)), 0, 1_000_000)
        for name, default in EMAIL_QUOTAS.items()
    }
)

# Nombre de reverse-proxies de confiance devant l'application : 0 = X-Forwarded-For ignoré
# (REMOTE_ADDR), N = l'adresse client est la N-ième en partant de la droite de X-Forwarded-For.
# Valeur contrôlée partout ; prod.py exige en plus qu'elle soit renseignée explicitement.
TRUSTED_PROXY_COUNT = validate_trusted_proxy_count(env("TRUSTED_PROXY_COUNT", default="0"))

# Médias (BE-021) : stockage S3 (AWS, Scaleway, MinIO en dev...) via boto3. Aucune valeur par défaut
# pour les secrets ni pour le bucket : storage.get_storage() échoue (ImproperlyConfigured) s'ils
# manquent, et prod.py les exige tous. S3_ENDPOINT_URL vide = AWS ; S3_PUBLIC_ENDPOINT_URL = adresse
# joignable par les clients (navigateur, mobile) qui sert à SIGNER les URL présignées, si elle
# diffère de l'adresse interne (ex. MinIO en Docker). MEDIA_PUBLIC_BASE_URL : préfixe public de
# lecture des miniatures (CDN ou bucket), sans slash final.
S3_ENDPOINT_URL = env("S3_ENDPOINT_URL", default="")
S3_PUBLIC_ENDPOINT_URL = env("S3_PUBLIC_ENDPOINT_URL", default="")
S3_BUCKET = env("S3_BUCKET", default="")
S3_REGION = env("S3_REGION", default="")
S3_ACCESS_KEY_ID = env("S3_ACCESS_KEY_ID", default="")
S3_SECRET_ACCESS_KEY = env("S3_SECRET_ACCESS_KEY", default="")
S3_ADDRESSING_STYLE = env("S3_ADDRESSING_STYLE", default="auto")  # "path" pour MinIO
MEDIA_PUBLIC_BASE_URL = env("MEDIA_PUBLIC_BASE_URL", default="")
MEDIA_UPLOAD_URL_TTL_SECONDS = env.int("MEDIA_UPLOAD_URL_TTL_SECONDS", default=600)
MEDIA_MAX_BYTES = env.int("MEDIA_MAX_BYTES", default=5 * 1024 * 1024)
# Garde-fou contre les images « bombes » (décompression) : au-delà, le média est refusé.
MEDIA_MAX_PIXELS = env.int("MEDIA_MAX_PIXELS", default=25_000_000)
# Quota de demandes d'URL d'envoi par utilisateur (fenêtre fixe).
# Réessais du worker sur erreur transitoire du stockage (attente exponentielle, 5 s à 300 s).
MEDIA_PROCESS_MAX_RETRIES = env.int("MEDIA_PROCESS_MAX_RETRIES", default=5)
# Reprise des échecs « storage_error » : l'original doit exister encore (règle de cycle de vie de
# `uploads/` à 24 h), d'où une fenêtre plus courte.
MEDIA_RETRY_WINDOW_HOURS = env.int("MEDIA_RETRY_WINDOW_HOURS", default=20)
# Photos qui ne servent plus nulle part : suppression définitive après ce délai (BE-021-d). Au
# moins un jour : la photo d'une annonce en cours de rédaction n'est rattachée qu'à la fin.
MEDIA_UNUSED_RETENTION_DAYS = validate_int_range(
    "MEDIA_UNUSED_RETENTION_DAYS", env("MEDIA_UNUSED_RETENTION_DAYS", default="7"), 1, 365
)
# Un stockage lent ne retient pas le worker : au-delà, le reste attend le passage suivant.
MEDIA_CLEANUP_MAX_SECONDS = validate_int_range(
    "MEDIA_CLEANUP_MAX_SECONDS", env("MEDIA_CLEANUP_MAX_SECONDS", default="600"), 10, 1500
)
MEDIA_CLEANUP_BATCH_SIZE = validate_int_range(
    "MEDIA_CLEANUP_BATCH_SIZE", env("MEDIA_CLEANUP_BATCH_SIZE", default="500"), 1, 5000
)
MEDIA_UPLOAD_LIMIT = env.int("MEDIA_UPLOAD_LIMIT", default=60)
MEDIA_UPLOAD_WINDOW_SECONDS = env.int("MEDIA_UPLOAD_WINDOW_SECONDS", default=3600)

# Annonces (BE-024) : au-delà, une publication qui attend toujours ses photos revient en
# brouillon ; la reprise (beat) passe toutes les 10 minutes.
LISTING_MAX_PER_SHOP = env.int("LISTING_MAX_PER_SHOP", default=100)  # non supprimées
LISTING_PUBLISH_DAILY_LIMIT = env.int("LISTING_PUBLISH_DAILY_LIMIT", default=20)  # par vitrine
LISTING_PROCESSING_TIMEOUT_HOURS = env.int("LISTING_PROCESSING_TIMEOUT_HOURS", default=24)

# Expiration puis archivage (BE-025). Une annonce publiée expire sans mise à jour du
# propriétaire ; archivée (définitif) tant de jours après son expiration. Le minimum de 7 jours
# évite qu'une faute de frappe retire tout le catalogue.
LISTING_EXPIRY_DAYS = validate_int_range(
    "LISTING_EXPIRY_DAYS", env("LISTING_EXPIRY_DAYS", default="60"), 7, 730
)
LISTING_ARCHIVE_AFTER_DAYS = validate_int_range(
    "LISTING_ARCHIVE_AFTER_DAYS", env("LISTING_ARCHIVE_AFTER_DAYS", default="90"), 7, 730
)
# Tâche quotidienne : annonces par transaction, et temps au-delà duquel elle rend la main et se
# replanifie.
LISTING_LIFECYCLE_BATCH_SIZE = validate_int_range(
    "LISTING_LIFECYCLE_BATCH_SIZE", env("LISTING_LIFECYCLE_BATCH_SIZE", default="50"), 1, 500
)
LISTING_LIFECYCLE_MAX_SECONDS = validate_int_range(
    "LISTING_LIFECYCLE_MAX_SECONDS", env("LISTING_LIFECYCLE_MAX_SECONDS", default="600"), 10, 1500
)

# Signalements par compte et par jour (BE-035).
REPORT_DAILY_LIMIT = env.int("REPORT_DAILY_LIMIT", default=20)
# Transactions (BE-032) : tentatives de confirmation par compte et par fenêtre, refus compris
# (ouvert si Redis tombe : l'unicité par jour reste garantie en base).
TRANSACTION_CREATE_LIMIT = env.int("TRANSACTION_CREATE_LIMIT", default=30)
TRANSACTION_CREATE_WINDOW_SECONDS = env.int("TRANSACTION_CREATE_WINDOW_SECONDS", default=3600)
# Code de passage par SMS (BE-033) : envois par vitrine, par numéro destinataire et au total, sur
# la même fenêtre (refus compris ; fermé si Redis tombe).
TRANSACTION_SMS_SHOP_LIMIT = validate_int_range(
    "TRANSACTION_SMS_SHOP_LIMIT", env("TRANSACTION_SMS_SHOP_LIMIT", default="50"), 0, 100_000
)
TRANSACTION_SMS_PHONE_LIMIT = validate_int_range(
    "TRANSACTION_SMS_PHONE_LIMIT", env("TRANSACTION_SMS_PHONE_LIMIT", default="3"), 0, 100
)
TRANSACTION_SMS_GLOBAL_LIMIT = validate_int_range(
    "TRANSACTION_SMS_GLOBAL_LIMIT",
    env("TRANSACTION_SMS_GLOBAL_LIMIT", default="1000"),
    0,
    1_000_000,
)
# Une fenêtre nulle ferait expirer les compteurs aussitôt : plus aucun quota.
TRANSACTION_SMS_WINDOW_SECONDS = validate_int_range(
    "TRANSACTION_SMS_WINDOW_SECONDS",
    env("TRANSACTION_SMS_WINDOW_SECONDS", default="86400"),
    60,
    604_800,
)
TRANSACTION_EXPIRY_BATCH_SIZE = validate_int_range(
    "TRANSACTION_EXPIRY_BATCH_SIZE", env("TRANSACTION_EXPIRY_BATCH_SIZE", default="200"), 1, 1000
)
# Empreinte du numéro d'un client sans compte, gardée pour le rattacher s'il en crée un (au moins
# le délai de contestation de 7 jours).
TRANSACTION_PHONE_HASH_RETENTION_DAYS = validate_int_range(
    "TRANSACTION_PHONE_HASH_RETENTION_DAYS",
    env("TRANSACTION_PHONE_HASH_RETENTION_DAYS", default="30"),
    7,
    365,
)

# Notifications (BE-061) : jetons push conservés par compte (les plus anciens sont retirés).
PUSH_MAX_TOKENS_PER_USER = validate_int_range(
    "PUSH_MAX_TOKENS_PER_USER", env("PUSH_MAX_TOKENS_PER_USER", default="5"), 1, 20
)

# Firebase Cloud Messaging (compte de service). Les trois valeurs ensemble ou aucune : sans elles
# le push est désactivé. La clé privée PEM tient sur une ligne, avec des « \n » littéraux.
FCM_PROJECT_ID = env("FCM_PROJECT_ID", default="")
FCM_CLIENT_EMAIL = env("FCM_CLIENT_EMAIL", default="")
FCM_PRIVATE_KEY = env("FCM_PRIVATE_KEY", default="")
FCM_CONNECT_TIMEOUT = env.float("FCM_CONNECT_TIMEOUT", default=2.0)
FCM_READ_TIMEOUT = env.float("FCM_READ_TIMEOUT", default=4.0)
# Envoi : essais au total (premier compris), attente avant le 2e en secondes (doublée ensuite),
# durée de conservation de l'historique en jours.
NOTIFICATION_MAX_ATTEMPTS = validate_int_range(
    "NOTIFICATION_MAX_ATTEMPTS", env("NOTIFICATION_MAX_ATTEMPTS", default="5"), 1, 10
)
NOTIFICATION_RETRY_DELAY = validate_int_range(
    "NOTIFICATION_RETRY_DELAY", env("NOTIFICATION_RETRY_DELAY", default="60"), 1, 3600
)
NOTIFICATION_RETENTION_DAYS = validate_int_range(
    "NOTIFICATION_RETENTION_DAYS", env("NOTIFICATION_RETENTION_DAYS", default="90"), 1, 730
)

# SMS de solde de fidélité (BE-043), par jour et pour tous les clients ; 0 : aucun.
BALANCE_SMS_DAILY_LIMIT = validate_int_range(
    "BALANCE_SMS_DAILY_LIMIT", env("BALANCE_SMS_DAILY_LIMIT", default="1000"), 0, 1_000_000
)

# Durée de cache (secondes) des listes de référence publiques.
REFERENTIALS_CACHE_TTL = env.int("REFERENTIALS_CACHE_TTL", default=3600)

LANGUAGE_CODE = "fr"
TIME_ZONE = "UTC"  # Conakry = UTC+0
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# Limitation de débit par défaut (requêtes / minute, fenêtre fixe, Redis). Anonyme : par IP ;
# authentifié : par compte. Généreux car de nombreux abonnés mobiles partagent une IP (CGNAT).
API_THROTTLE_ANON_PER_MINUTE = env.int("API_THROTTLE_ANON_PER_MINUTE", default=120)
API_THROTTLE_USER_PER_MINUTE = env.int("API_THROTTLE_USER_PER_MINUTE", default=300)

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "apps.accounts.authentication.DeviceJWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_THROTTLE_CLASSES": ["apps.core.throttling.DefaultRateThrottle"],
    "DEFAULT_PAGINATION_CLASS": "apps.core.pagination.DefaultCursorPagination",
    "PAGE_SIZE": 20,
    "EXCEPTION_HANDLER": "apps.core.exceptions.api_exception_handler",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
}

# Jetons JWT. Clé de signature DÉDIÉE (>= 32 caractères, distincte de DJANGO_SECRET_KEY et des
# autres clés) : OBLIGATOIRE, le démarrage échoue sans elle. Algorithme explicite (HMAC).
JWT_SIGNING_KEY = env("JWT_SIGNING_KEY")
SIMPLE_JWT = {
    "ALGORITHM": "HS256",
    "SIGNING_KEY": JWT_SIGNING_KEY,
    "VERIFYING_KEY": "",
    "ACCESS_TOKEN_LIFETIME": timedelta(seconds=env.int("JWT_ACCESS_LIFETIME_SECONDS", default=900)),
    "REFRESH_TOKEN_LIFETIME": timedelta(
        seconds=env.int("JWT_REFRESH_LIFETIME_SECONDS", default=30 * 86400)
    ),
    "ROTATE_REFRESH_TOKENS": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
    "UPDATE_LAST_LOGIN": False,
}

# Commandes de paiement (BE-045) : délai pour payer et quota de création par compte.
# Boost payé mais non applicable : il démarre si l'annonce redevient boostable dans ce délai après
# le paiement ; au-delà, la commande est à rembourser à la main (BE-048).
PAYMENT_BOOST_ACTIVATION_DAYS = validate_int_range(
    "PAYMENT_BOOST_ACTIVATION_DAYS", env("PAYMENT_BOOST_ACTIVATION_DAYS", default="30"), 1, 365
)
PAYMENT_ORDER_TTL_SECONDS = env.int("PAYMENT_ORDER_TTL_SECONDS", default=900)
PAYMENT_ORDER_LIMIT = env.int("PAYMENT_ORDER_LIMIT", default=20)
PAYMENT_ORDER_WINDOW_SECONDS = env.int("PAYMENT_ORDER_WINDOW_SECONDS", default=3600)

# Orange Money (BE-046) : désactivé tant que les six premières valeurs ne sont pas toutes
# renseignées. Secrets sans valeur par défaut utilisable. CURRENCY : « OUV » en bac à sable.
ORANGE_MONEY_BASE_URL = env("ORANGE_MONEY_BASE_URL", default="")
ORANGE_MONEY_COUNTRY = env("ORANGE_MONEY_COUNTRY", default="")
ORANGE_MONEY_CLIENT_ID = env("ORANGE_MONEY_CLIENT_ID", default="")
ORANGE_MONEY_CLIENT_SECRET = env("ORANGE_MONEY_CLIENT_SECRET", default="")
ORANGE_MONEY_MERCHANT_KEY = env("ORANGE_MONEY_MERCHANT_KEY", default="")
ORANGE_MONEY_CURRENCY = env("ORANGE_MONEY_CURRENCY", default="GNF")
# Bac à sable de l'opérateur : refusé en production sans cet accord explicite (préproduction).
ORANGE_MONEY_SANDBOX = env.bool("ORANGE_MONEY_SANDBOX", default=False)
ORANGE_MONEY_ALLOWED_IPS: list[str] = [
    network.strip()
    for network in env.list("ORANGE_MONEY_ALLOWED_IPS", default=[])
    if network.strip()
]
# Bornés : une notification enchaîne deux appels dans la requête (délai gunicorn : 30 s).
ORANGE_MONEY_CONNECT_TIMEOUT = validate_int_range(
    "ORANGE_MONEY_CONNECT_TIMEOUT", env("ORANGE_MONEY_CONNECT_TIMEOUT", default="3"), 1, 5
)
ORANGE_MONEY_READ_TIMEOUT = validate_int_range(
    "ORANGE_MONEY_READ_TIMEOUT", env("ORANGE_MONEY_READ_TIMEOUT", default="8"), 1, 9
)
# MTN MoMo (BE-047) : désactivé tant que les cinq premières valeurs ne sont pas toutes renseignées.
# CURRENCY : « EUR » en bac à sable.
MTN_MOMO_BASE_URL = env("MTN_MOMO_BASE_URL", default="")
MTN_MOMO_TARGET_ENVIRONMENT = env("MTN_MOMO_TARGET_ENVIRONMENT", default="")
MTN_MOMO_API_USER = env("MTN_MOMO_API_USER", default="")
MTN_MOMO_API_KEY = env("MTN_MOMO_API_KEY", default="")
MTN_MOMO_SUBSCRIPTION_KEY = env("MTN_MOMO_SUBSCRIPTION_KEY", default="")
MTN_MOMO_CURRENCY = env("MTN_MOMO_CURRENCY", default="GNF")
MTN_MOMO_SANDBOX = env.bool("MTN_MOMO_SANDBOX", default=False)
MTN_MOMO_ALLOWED_IPS: list[str] = [
    network.strip() for network in env.list("MTN_MOMO_ALLOWED_IPS", default=[]) if network.strip()
]
MTN_MOMO_CONNECT_TIMEOUT = validate_int_range(
    "MTN_MOMO_CONNECT_TIMEOUT", env("MTN_MOMO_CONNECT_TIMEOUT", default="3"), 1, 5
)
MTN_MOMO_READ_TIMEOUT = validate_int_range(
    "MTN_MOMO_READ_TIMEOUT", env("MTN_MOMO_READ_TIMEOUT", default="8"), 1, 9
)
# Demandes poussées sur un même téléphone, tous comptes confondus (refus si Redis tombe).
PAYMENT_PAYER_LIMIT = validate_int_range(
    "PAYMENT_PAYER_LIMIT", env("PAYMENT_PAYER_LIMIT", default="5"), 1, 1000
)
PAYMENT_PAYER_WINDOW_SECONDS = validate_int_range(
    "PAYMENT_PAYER_WINDOW_SECONDS", env("PAYMENT_PAYER_WINDOW_SECONDS", default="3600"), 60, 86_400
)
# Interrogations déclenchées par les notifications : au plus N par commande et par adresse.
PAYMENT_WEBHOOK_ORDER_LIMIT = env.int("PAYMENT_WEBHOOK_ORDER_LIMIT", default=5)
PAYMENT_WEBHOOK_IP_LIMIT = env.int("PAYMENT_WEBHOOK_IP_LIMIT", default=120)
PAYMENT_WEBHOOK_WINDOW_SECONDS = env.int("PAYMENT_WEBHOOK_WINDOW_SECONDS", default=60)
# Fausses notifications acceptées d'une même adresse sur la fenêtre, avant de les couper (BE-049).
PAYMENT_WEBHOOK_REFUSAL_LIMIT = validate_int_range(
    "PAYMENT_WEBHOOK_REFUSAL_LIMIT", env("PAYMENT_WEBHOOK_REFUSAL_LIMIT", default="30"), 1, 10_000
)
# Durée pendant laquelle une commande sans issue est encore demandée à l'opérateur (jours).
PAYMENT_CHECK_MAX_DAYS = validate_int_range(
    "PAYMENT_CHECK_MAX_DAYS", env("PAYMENT_CHECK_MAX_DAYS", default="7"), 1, 90
)
# Page du client après le paiement ou l'abandon (jamais déduite de la requête).
PAYMENT_RETURN_URL = env("PAYMENT_RETURN_URL", default=f"{PUBLIC_BASE_URL}/paiements/retour")

SPECTACULAR_SETTINGS = {
    "TITLE": "Boutik224 API",
    "DESCRIPTION": "API de la plateforme Boutik224 (annonces, métiers, fidélisation).",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    # Préfixe fixé : tags stables par ressource (/api/v1/health/ -> « health »), indépendants
    # des routes de docs et des sondes racine (/health/, /metrics).
    "SCHEMA_PATH_PREFIX": r"/api/v[0-9]+",
    # Noms stables des listes de valeurs qui partagent un nom de champ avec d'autres modules.
    "ENUM_NAME_OVERRIDES": {
        "PaymentOrderStatusEnum": "apps.payments.models.PaymentOrder.Status",
        "PaymentProductEnum": "apps.payments.models.Product",
        "BoostStateEnum": "apps.payments.models.BoostState",
        "TransactionStatusEnum": "apps.trust.models.Transaction.Status",
        "TransactionMethodEnum": "apps.trust.models.Transaction.Method",
        "CommissionStatusEnum": "apps.ambassadors.models.Commission.Status",
        "ReportStatusEnum": "apps.trust.models.Report.Status",
        "TargetEnum": "apps.trust.models.Report.Target",  # nom publié avant la modération
        "ReasonEnum": "apps.trust.models.Report.Reason",
        "ModerationTargetEnum": "apps.backoffice.models.ModerationAction.Target",
        "ModerationActionEnum": "apps.backoffice.models.ModerationAction.Action",
        "DisputeStatusEnum": "apps.trust.models.Dispute.Status",
        "RewardStatusEnum": "apps.loyalty.models.Reward.Status",
        "SettingChangeKindEnum": "apps.backoffice.models.SettingChange.Kind",
        "LoyaltyProgramKindEnum": "apps.loyalty.models.Program.Kind",
        "KindEnum": "apps.listings.models.Listing.Kind",  # nom publié avant la fidélité
        "AccountRoleEnum": "apps.accounts.models.User.Role",
        "TeamRoleEnum": "apps.backoffice.api.account_serializers.TEAM_ROLES",
        "LegalDocumentEnum": "apps.accounts.api.serializers.PENDING_DOCUMENTS",
        "OtpChannelEnum": ["sms", "email", "both"],
        "ConfirmationChannelEnum": ["sms", "email"],
    },
    # Ordre important : postprocess_schema_enums reconstruit les composants et écarterait
    # ErrorResponse (non référencé tant qu'aucun endpoint protégé n'existe) s'il passait après.
    "POSTPROCESSING_HOOKS": [
        "drf_spectacular.hooks.postprocess_schema_enums",
        "apps.core.api.schema_hooks.add_error_responses",
    ],
}

# Swagger UI, Redoc et schéma brut : activés uniquement par les settings de dev.
API_DOCS_ENABLED = False

CELERY_BROKER_URL = env("CELERY_BROKER_URL", default="redis://localhost:6379/1")
CELERY_RESULT_BACKEND = None
CELERY_TASK_ACKS_LATE = True
# Processus du worker perdu (mémoire, SIGKILL) : message remis en file, pas acquitté. Toute tâche
# doit donc être idempotente ; les événements bornent en plus leurs redélivraisons
# (apps.core.tasks).
CELERY_TASK_REJECT_ON_WORKER_LOST = True
CELERY_TASK_SERIALIZER = "json"
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TIMEZONE = "UTC"
CELERY_TASK_DEFAULT_QUEUE = "default"

# Outbox : publisher (classe importable) et fréquence du relais (secondes)
OUTBOX_PUBLISHER = env("OUTBOX_PUBLISHER", default="apps.core.publishers.CeleryEventPublisher")
OUTBOX_EVENTS_QUEUE = env("OUTBOX_EVENTS_QUEUE", default="events")
OUTBOX_RELAY_INTERVAL = env.float("OUTBOX_RELAY_INTERVAL", default=5.0)
# Files déclarées côté broker : `default` (tâches courantes), `events` (dispatch des événements) et
# `notifications` (envois push). Chacune doit être consommée par un worker (voir compose.yaml) ;
# `notifications` a le SIEN : une panne FCM n'occupe aucun processus qui envoie les SMS d'OTP.
# Exchange et clé propres à chaque file (sinon `events` serait liée à l'exchange `default`).
NOTIFICATIONS_QUEUE = "notifications"
EMAILS_QUEUE = "emails"  # SMTP, lent : worker à part, jamais la file des SMS (BE-014-a)
OTP_QUEUE = "otp"  # codes demandés par e-mail : durée fixe par tâche (accounts/email_login)
CELERY_TASK_QUEUES = tuple(
    Queue(name, Exchange(name), routing_key=name)
    for name in ("default", OUTBOX_EVENTS_QUEUE, NOTIFICATIONS_QUEUE, EMAILS_QUEUE, OTP_QUEUE)
)
# Seul l'envoi (appels réseau lents) est isolé ; reprise et purge restent sur `default`.
CELERY_TASK_ROUTES = {
    "apps.core.notifications.tasks.deliver_notification": {"queue": NOTIFICATIONS_QUEUE},
    "apps.loyalty.tasks.send_balance_sms": {"queue": NOTIFICATIONS_QUEUE},
    "apps.accounts.tasks.otp_slot": {"queue": OTP_QUEUE},
    "apps.accounts.tasks.otp_worker_heartbeat": {"queue": OTP_QUEUE},
    "apps.accounts.tasks.email_worker_heartbeat": {"queue": EMAILS_QUEUE},
    # Dure un appel de plus par SMS en attente : jamais sur les exécutants des codes (BE-014-a).
    "apps.core.tasks.refresh_sms_statuses": {"queue": NOTIFICATIONS_QUEUE},
    "apps.accounts.tasks.send_account_email": {"queue": EMAILS_QUEUE},
    "apps.accounts.tasks.send_previous_address_notice": {"queue": EMAILS_QUEUE},
}
# Reprise d'un handler en échec : nombre total d'essais (premier compris), attente exponentielle
# `base * 2^(essai-1)` plafonnée à `max` (secondes).
EVENT_HANDLER_MAX_ATTEMPTS = env.int("EVENT_HANDLER_MAX_ATTEMPTS", default=5)
EVENT_HANDLER_BACKOFF_BASE = env.float("EVENT_HANDLER_BACKOFF_BASE", default=5.0)
EVENT_HANDLER_BACKOFF_MAX = env.float("EVENT_HANDLER_BACKOFF_MAX", default=300.0)
# Une reprise sans activité depuis ce délai (secondes) redevient un échec rejouable ; à garder
# nettement supérieur à EVENT_HANDLER_BACKOFF_MAX.
EVENT_RETRYING_STALE_AFTER = env.float("EVENT_RETRYING_STALE_AFTER", default=3600.0)
CELERY_BEAT_SCHEDULE = {
    # Commandes non payées après 15 minutes (aussi vérifié à la lecture et à chaque transition).
    "payments-expire-orders": {
        "task": "apps.payments.tasks.expire_payment_orders",
        "schedule": 60.0,
    },
    "payments-check-pending": {
        "task": "apps.payments.tasks.check_pending_payments",
        "schedule": 60.0,
        "options": {"expires": 60},  # une file en retard n'empile pas les passages
    },
    "payments-report-yesterday": {
        "task": "apps.payments.tasks.report_yesterday",
        "schedule": crontab(hour=9, minute=0),
    },
    # Boost (BE-048) : fin automatique, puis commandes payées en attente ou terminées.
    "listings-boosts": {
        "task": "apps.listings.tasks.sync_listing_boosts",
        "schedule": 60.0,
        "options": {"expires": 60},
    },
    "payments-boosts": {
        "task": "apps.payments.tasks.process_boosts",
        "schedule": 60.0,
        "options": {"expires": 60},
    },
    "listings-resume-processing": {
        "task": "apps.listings.tasks.resume_processing_listings",
        "schedule": 600.0,
    },
    # Une fois par jour, au matin à Conakry (UTC) : au plus une notification par vitrine et par
    # lot, à une heure où le propriétaire peut agir.
    "listings-lifecycle": {
        "task": "apps.listings.tasks.apply_listing_lifecycle",
        "schedule": crontab(hour=8, minute=0),
    },
    # Purges de comptes supprimés abandonnées après les réessais de la tâche (stockage en panne).
    "listings-account-purge-resume": {
        "task": "apps.listings.tasks.resume_account_purges",
        "schedule": crontab(minute=40),
    },
    "listings-media-cleanup": {
        "task": "apps.listings.tasks.cleanup_unused_media",
        "schedule": crontab(minute=20),
    },
    "shops-publish-audience": {
        "task": "apps.shops.tasks.publish_audience",
        "schedule": 60.0,
    },
    "loyalty-expire-rewards": {
        "task": "apps.loyalty.tasks.expire_rewards",
        "schedule": crontab(minute=50),
    },
    "loyalty-close-inactive-cards": {
        "task": "apps.loyalty.tasks.close_inactive_cards",
        "schedule": crontab(minute=5),
    },
    "trust-expire-transactions": {
        "task": "apps.trust.tasks.expire_transactions",
        "schedule": 600.0,
    },
    "events-release-stale-retries": {
        "task": "apps.core.tasks.release_stale_retries",
        "schedule": 600.0,
    },
    # Notifications dont le message s'est perdu ou dont l'envoi a été interrompu.
    "notifications-resume": {
        "task": "apps.core.notifications.tasks.resume_notifications",
        "schedule": 60.0,
    },
    "notifications-purge": {
        "task": "apps.core.notifications.tasks.purge_notifications",
        "schedule": crontab(hour=3, minute=30),
    },
    "outbox-relay": {
        "task": "apps.core.tasks.relay_outbox",
        "schedule": OUTBOX_RELAY_INTERVAL,
    },
    "admin-otp-trace-purge": {
        "task": "apps.accounts.tasks.purge_admin_otp_traces",
        "schedule": crontab(hour=3, minute=0),
    },
    **{
        f"accounts-{name.replace('_', '-')}": {
            "task": f"apps.accounts.tasks.{name}",
            "schedule": 30.0,
            "options": {"expires": 30},
        }
        for name in ("otp_worker_heartbeat", "email_worker_heartbeat")
    },
    "accounts-purge-previous-email-addresses": {
        "task": "apps.accounts.tasks.purge_previous_email_addresses",
        "schedule": crontab(hour=3, minute=20),
    },
    "sms-status-refresh": {
        "task": "apps.core.tasks.refresh_sms_statuses",
        "schedule": env.float("SMS_STATUS_REFRESH_INTERVAL", default=300.0),
    },
}

# Codes OTP envoyés par SMS, lisibles en DÉVELOPPEMENT local (apps.core.otp_dev_log).
# Vide = désactivé. Volontairement NON lu depuis l'environnement ici : seul dev.py l'active.
OTP_DEV_LOG_FILE = ""

# Logs JSON sur stdout (12-factor), avec identifiant de requête et masquage des données
# sensibles (téléphones, jetons) sur CHAQUE handler : tout nouveau handler doit déclarer
# `"filters": ["request_id", "redact"]` et `"formatter": "json"` (vérifié par un test).
LOG_LEVEL = env("LOG_LEVEL", default="INFO")
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "request_id": {"()": "apps.core.request_context.RequestIdFilter"},
        "redact": {"()": "apps.core.log_filters.RedactionFilter"},
    },
    "formatters": {
        "json": {
            "()": "apps.core.log_filters.RedactingJsonFormatter",
            "format": "%(asctime)s %(levelname)s %(name)s %(message)s %(request_id)s",
            "rename_fields": {"asctime": "timestamp", "levelname": "level"},
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "json",
            "filters": ["request_id", "redact"],
        },
        # Inerte tant que OTP_DEV_LOG_FILE est vide ou DEBUG faux.
        "otp_dev_file": {
            "()": "apps.core.otp_dev_log.OtpDevFileHandler",
            "formatter": "json",
            "filters": ["request_id", "redact"],
        },
    },
    "loggers": {
        # Codes OTP : uniquement vers le fichier dédié, jamais vers la console.
        "boutik224.otp_dev": {"handlers": ["otp_dev_file"], "level": "INFO", "propagate": False},
        # Remplace le handler texte de runserver, qui logue les URL (et leurs paramètres) en clair.
        "django.server": {"handlers": ["console"], "level": "INFO", "propagate": False},
        # Le handler de développement de Django n'est pas masqué : la racine s'en charge.
        "django": {"handlers": [], "level": "INFO", "propagate": True},
        # « Error handling request <url> » : gunicorn a son propre handler, à remplacer.
        "gunicorn.error": {"handlers": ["console"], "level": "INFO", "propagate": False},
    },
    "root": {"handlers": ["console"], "level": LOG_LEVEL},
}

# Celery ne doit pas remplacer la configuration de logs ci-dessus dans les workers.
CELERY_WORKER_HIJACK_ROOT_LOGGER = False
