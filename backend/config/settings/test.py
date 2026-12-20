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

from .base import *  # noqa: E402, F403

ALLOWED_HOSTS = ["testserver", "localhost"]
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
CELERY_TASK_ALWAYS_EAGER = True
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
