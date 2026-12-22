"""Configuration de gunicorn (image de production).

Réglages par variables d'environnement. Seuls les chiffres ASCII sont acceptés ; une valeur
invalide ou nulle est ignorée (défaut utilisé), une valeur trop grande est ramenée au plafond :
  GUNICORN_WORKERS   processus (défaut 3, plafond 32 ; `WEB_CONCURRENCY` accepté en repli)
  GUNICORN_THREADS   threads par processus (défaut 2, plafond 16)
  GUNICORN_TIMEOUT   secondes avant qu'un worker bloqué soit redémarré (défaut 30, plafond 300)

Métriques Prometheus : avec plusieurs processus, `/metrics` agrège les fichiers du dossier
PROMETHEUS_MULTIPROC_DIR (défaut : dossier temporaire du conteneur), vidé au démarrage du maître ;
la jauge d'un worker terminé est retirée par `child_exit`. Voir `apps/core/prom_multiproc.py`.

L'envoi des SMS OTP se fait en arrière-plan (worker Celery) : une panne du fournisseur n'occupe
plus un processus de l'API. Règle empirique : workers = 2 x coeurs + 1 sur une machine dédiée.
"""

import os
import re
import tempfile

from prometheus_client import multiprocess

from apps.core import prom_multiproc

bind = "0.0.0.0:8000"
worker_class = "gthread"


MAX_WORKERS = 32
MAX_THREADS = 16
MAX_TIMEOUT = 300


def _bounded_int(*names: str, default: int, maximum: int) -> int:
    """Premier entier décimal ASCII > 0 parmi les variables, plafonné ; sinon `default`.

    `str.isdigit()` accepterait « ² » ou les chiffres arabes (et `int()` planterait) : on exige
    des chiffres ASCII.
    """
    for name in names:
        raw = os.environ.get(name, "")
        digits = raw.lstrip("0") if re.fullmatch(r"[0-9]+", raw) else ""
        if digits:
            # Plus de 9 chiffres : bien au-delà du plafond (et `int()` plante dès 4300 chiffres).
            return maximum if len(digits) > 9 else min(int(digits), maximum)
    return default


workers = _bounded_int("GUNICORN_WORKERS", "WEB_CONCURRENCY", default=3, maximum=MAX_WORKERS)
threads = _bounded_int("GUNICORN_THREADS", default=2, maximum=MAX_THREADS)
timeout = _bounded_int("GUNICORN_TIMEOUT", default=30, maximum=MAX_TIMEOUT)

# Doit être défini dans le processus maître, avant le fork : les workers héritent de la variable
# et `prometheus_client` choisit son mode à l'import de la première métrique.
os.environ.setdefault(
    prom_multiproc.ENV_VAR, os.path.join(tempfile.gettempdir(), "boutik-prometheus-multiproc")
)


def on_starting(server) -> None:
    """Maître démarré, aucun worker encore lancé : repart d'un dossier de métriques vide."""
    prom_multiproc.prepare_directory(os.environ[prom_multiproc.ENV_VAR])


def child_exit(server, worker) -> None:
    """Un worker se termine : ses jauges « live » sont retirées (ses compteurs restent cumulés)."""
    multiprocess.mark_process_dead(worker.pid)
