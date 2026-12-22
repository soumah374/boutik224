"""Métriques Prometheus multi-processus (gunicorn, worker Celery).

`prometheus_client` passe en mode multiprocess quand `PROMETHEUS_MULTIPROC_DIR` est défini AVANT
l'import des métriques : chaque processus écrit ses valeurs dans des fichiers `<type>_<pid>.db` de
ce dossier, et `/metrics` les agrège. Règles d'exploitation :

- un dossier PAR SERVICE (api, worker), jamais partagé en écriture : deux conteneurs peuvent avoir
  le même PID, donc les mêmes noms de fichiers ;
- le dossier est vidé au démarrage du service (`python -m apps.core.prom_multiproc`, ou le hook
  `on_starting` de gunicorn) : les valeurs d'une exécution précédente ne doivent pas rester ;
- l'API lit en plus le dossier du worker (réglage `METRICS_EXTRA_MULTIPROC_DIRS`, volume en lecture
  seule) : c'est ce qui rend visibles les compteurs incrémentés dans les tâches Celery.

Module sans dépendance à Django (utilisé par `gunicorn.conf.py` et en ligne de commande).
"""

from __future__ import annotations

import glob
import logging
import os
import sys
from collections.abc import Iterable, Iterator

from prometheus_client.metrics_core import Metric
from prometheus_client.multiprocess import MultiProcessCollector

ENV_VAR = "PROMETHEUS_MULTIPROC_DIR"
METRIC_FILES = "*.db"

logger = logging.getLogger(__name__)


def own_directory() -> str | None:
    """Dossier où CE processus écrit ses métriques, ou None (mode mono-processus)."""
    return os.environ.get(ENV_VAR) or None


def prepare_directory(path: str) -> None:
    """Crée le dossier s'il manque et supprime les fichiers de métriques d'une exécution précédente.

    Refuse un chemin relatif ou la racine (le nettoyage ne doit jamais viser autre chose qu'un
    dossier dédié) ; ne supprime que les fichiers `*.db`.
    """
    resolved = os.path.realpath(path)
    if not os.path.isabs(path) or resolved == os.path.dirname(resolved) or ".." in path.split("/"):
        raise ValueError(
            f"{ENV_VAR} doit être un chemin absolu vers un dossier dédié aux métriques."
        )
    os.makedirs(resolved, exist_ok=True)
    for stale in glob.glob(os.path.join(resolved, METRIC_FILES)):
        os.remove(stale)


class MultiDirectoryCollector:
    """Agrège les fichiers de plusieurs dossiers multiprocess (API et worker)."""

    def __init__(self, directories: Iterable[str]) -> None:
        self.directories = [d for d in directories if d]

    def collect(self) -> Iterator[Metric]:
        files: list[str] = []
        for directory in self.directories:
            if not os.path.isdir(directory):
                logger.warning("metrics_directory_missing")
                continue
            files.extend(sorted(glob.glob(os.path.join(directory, METRIC_FILES))))
        yield from MultiProcessCollector.merge(files, accumulate=True)


def main() -> int:
    """`python -m apps.core.prom_multiproc` : prépare le dossier de `PROMETHEUS_MULTIPROC_DIR`."""
    path = own_directory()
    if path is None:
        print(f"{ENV_VAR} n'est pas défini.", file=sys.stderr)  # noqa: T201
        return 1
    try:
        prepare_directory(path)
    except ValueError as error:
        print(str(error), file=sys.stderr)  # noqa: T201
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
