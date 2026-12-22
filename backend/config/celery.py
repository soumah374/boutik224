import importlib
import importlib.util
import logging
import os
from collections.abc import Iterable
from typing import Any

from celery import Celery
from celery.signals import import_modules

# Même choix que wsgi/asgi : sans réglage explicite, production (donc tous les contrôles de
# démarrage). Le développement le demande explicitement (compose.yaml, .env).
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.prod")

logger = logging.getLogger(__name__)

app = Celery("boutik224")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()


def import_event_handlers(app_names: Iterable[str]) -> list[str]:
    """Importe `<app>.handlers` (s'il existe) pour remplir le registre des consommateurs.

    Sans cet import, un worker ne connaîtrait aucun handler. Un module absent est ignoré ;
    une erreur d'import dans un module existant remonte (un handler cassé ne doit pas se taire).
    """
    imported = []
    for name in app_names:
        module = f"{name}.handlers"
        if importlib.util.find_spec(module) is None:
            continue
        importlib.import_module(module)
        imported.append(module)
    return imported


@import_modules.connect
def _import_handlers_in_worker(**kwargs: Any) -> None:
    from django.apps import apps

    imported = import_event_handlers(
        config.name for config in apps.get_app_configs() if config.name.startswith("apps.")
    )
    logger.info("Handlers d'événements importés : %s", ", ".join(imported) or "aucun")
