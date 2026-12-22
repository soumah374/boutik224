"""Configuration de gunicorn (image de production).

Réglages par variables d'environnement, valeurs invalides ignorées (défaut utilisé) :
  GUNICORN_WORKERS   processus (défaut 3 ; `WEB_CONCURRENCY` accepté en repli)
  GUNICORN_THREADS   threads par processus (défaut 2)
  GUNICORN_TIMEOUT   secondes avant qu'un worker bloqué soit redémarré (défaut 30)

L'envoi des SMS OTP se fait en arrière-plan (worker Celery) : une panne du fournisseur n'occupe
plus un processus de l'API. Règle empirique : workers = 2 x coeurs + 1 sur une machine dédiée.
"""

import os

bind = "0.0.0.0:8000"
worker_class = "gthread"


def _positive_int(*names: str, default: int) -> int:
    for name in names:
        raw = os.environ.get(name, "")
        if raw.isdigit() and int(raw) > 0:
            return int(raw)
    return default


workers = _positive_int("GUNICORN_WORKERS", "WEB_CONCURRENCY", default=3)
threads = _positive_int("GUNICORN_THREADS", default=2)
timeout = _positive_int("GUNICORN_TIMEOUT", default=30)
