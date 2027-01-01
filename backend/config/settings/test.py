import os

os.environ.setdefault("DJANGO_SECRET_KEY", "test-only-secret-key-not-for-production")
os.environ.setdefault("DATABASE_URL", "postgis://boutik:boutik@localhost:5432/boutik224")

# Clés de TEST uniquement (déterministes, sans valeur secrète) : jamais utilisées ailleurs.
# La deuxième clé de chiffrement sert à tester la rotation (MultiFernet).
os.environ.setdefault(
    "FIELD_ENCRYPTION_KEYS",
    "gxrjb9tbgwqnNhy8kCfmxc9STGsi84WN-0eg3bPWwBw=,_BMkkraqkeVeVP3U1b4l2qjJwX5ZWaadcj_ti5VJbKM=",
)
os.environ.setdefault("BLIND_INDEX_KEY", "test-only-blind-index-key-0123456789abcdef")

os.environ.setdefault("OTP_HASH_KEY", "test-only-otp-hash-key-0123456789abcdef-xyz")

os.environ.setdefault("JWT_SIGNING_KEY", "test-only-jwt-signing-key-0123456789abcdef-jwt")

os.environ.setdefault("SHOP_QR_SIGNING_KEY", "test-only-shop-qr-signing-key-0123456789-qr")
# Valeur FORCÉE (pas setdefault) : le compose de dev fournit une URL http locale, alors que les
# tests comparent des URL exactes et que prod.py exige https (base.py est mis en cache).
os.environ["PUBLIC_BASE_URL"] = "https://boutik224.test"

from .base import *  # noqa: E402, F403

ALLOWED_HOSTS = ["testserver", "localhost"]
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
CELERY_TASK_ALWAYS_EAGER = True
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

# Aucun Redis ni SMS réel en test : faux Redis en mémoire et faux fournisseur SMS.
REDIS_CLIENT_FACTORY = "apps.core.tests.fake_redis.factory"
SMS_PROVIDERS = ["memory"]
EMAIL_PROVIDER = "memory"
OTP_SLOT_MS = 0  # envoi sur place ; la durée fixe a ses propres tests

# S3 simulé (moto) : valeurs factices, aucun accès réseau (les tests de prod.py ont les leurs).
S3_ENDPOINT_URL = ""
S3_PUBLIC_ENDPOINT_URL = ""
S3_BUCKET = "boutik224-test"
S3_REGION = "eu-west-1"
S3_ACCESS_KEY_ID = "testing"
S3_SECRET_ACCESS_KEY = "testing"  # noqa: S105  # nosec B105
MEDIA_PUBLIC_BASE_URL = "https://media.boutik224.test"
