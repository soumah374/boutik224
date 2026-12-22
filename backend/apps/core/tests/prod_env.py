"""Environnement de production FACTICE mais valide, pour les tests qui chargent prod.py.

Aucune valeur ici n'est secrète : ce sont des clés générées pour les tests, qui ne servent
nulle part ailleurs. Elles ne contiennent aucun marqueur de développement ni de test (sinon
prod.py les refuserait).
"""

import importlib
import os
import subprocess
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[3]

PROD_SECRETS = {
    "DJANGO_SECRET_KEY": "-F5kd-p4meSvQ5pZ7Raf0fgTrR2-quDgP8WBiTRMRWAKpIMxNWxNVSTQ9UUtyRRU",
    "FIELD_ENCRYPTION_KEYS": (
        "aq6A4Eg0o0ayIFlvDiK-zRt9oMy2FR0g2QrObdpveRM=,CD2HKdis91jqCyjPL_m8HXcQP7z8iOeWrEH04NQtSMs="
    ),
    "BLIND_INDEX_KEY": "CMPydf34R_LizmzUnobiiCBVOxtTvO0QLd8jNsCKGu2CdJqtV4wloYuILblgF5OI",
    "OTP_HASH_KEY": "R54pi3g-6tYRY62e41XS5twk1Qg1_m7VoXSVKZLRf69r3N6gZqzg5VB7QUSt_VB9",
    "JWT_SIGNING_KEY": "KGNbdaHD4NcpPUzLWOS-4bBlrsXo0iSpcNrIIrOS2jpOE-4c3owAVnhXIx8ZYY9P",
    "SHOP_QR_SIGNING_KEY": "K4bACnUvzjGoMzxdXtE32DIeIpMd2BB-GGfpt9PS_9-iw6b_H0Jdu_lmWYKICV0-",
}

PROD_ENV = {
    **PROD_SECRETS,
    "DJANGO_ALLOWED_HOSTS": "api.boutik224.example",
    "DATABASE_URL": "postgis://boutik:not-a-real-password@db.internal:5432/boutik224",
    "PUBLIC_BASE_URL": "https://boutik224.example",
    "TRUSTED_PROXY_COUNT": "1",
    "SMS_PROVIDERS": "aggregator",
    "SMS_AGGREGATOR_BASE_URL": "https://agg.example.test/api",
    "SMS_AGGREGATOR_API_KEY": "agg-prod-key-not-a-real-secret",
    "SMS_AGGREGATOR_SENDER_ID": "Boutik224",
    "S3_BUCKET": "boutik224-media",
    "S3_REGION": "eu-west-3",
    "S3_ACCESS_KEY_ID": "s3-prod-id-not-a-real-secret",
    "S3_SECRET_ACCESS_KEY": "s3-prod-key-not-a-real-secret",
    "MEDIA_PUBLIC_BASE_URL": "https://media.boutik224.example",
}

_MODULES = ("config.settings.prod", "config.settings.base")


def import_prod(monkeypatch, **overrides):
    """Importe config.settings.prod de façon isolée ; `None` retire la variable."""
    for name, value in {**PROD_ENV, **overrides}.items():
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)
    for module in _MODULES:
        monkeypatch.delitem(sys.modules, module, raising=False)
    try:
        return importlib.import_module("config.settings.prod")
    finally:
        for module in _MODULES:
            sys.modules.pop(module, None)


def boot_prod(**overrides) -> subprocess.CompletedProcess[str]:
    """Démarre Django (`django.setup()`, donc tous les contrôles `ready()`) avec les settings de
    production dans un sous-processus, environnement réduit au strict nécessaire. Aucune base
    ni service externe n'est contacté, et aucune commande de gestion n'est lancée."""
    env = {
        key: value for key, value in os.environ.items() if key in ("PATH", "HOME", "LANG", "TMPDIR")
    }
    env.update({k: v for k, v in {**PROD_ENV, **overrides}.items() if v is not None})
    env["DJANGO_SETTINGS_MODULE"] = "config.settings.prod"
    code = "import django; django.setup(); from django.conf import settings; print(settings.DEBUG)"
    return subprocess.run(  # noqa: S603
        [sys.executable, "-c", code],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
