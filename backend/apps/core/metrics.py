"""Endpoint /metrics (Prometheus) protégé par liste de réseaux autorisés.

L'adresse testée est `REMOTE_ADDR` (adresse TCP du pair). `X-Forwarded-For` est ignoré :
il est falsifiable par le client.
En mode multiprocess (`PROMETHEUS_MULTIPROC_DIR`, voir `prom_multiproc`), la page agrège les
processus de l'API (gunicorn) et le dossier du worker Celery.
Derrière un reverse proxy, c'est l'adresse du proxy qui est vue : n'autoriser que le réseau
du scraper Prometheus et ne pas router /metrics vers l'extérieur.
"""

import ipaddress
import logging

from django.conf import settings
from django.http import Http404, HttpRequest, HttpResponse, HttpResponseForbidden
from django_prometheus.exports import ExportToDjangoView
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, generate_latest

from apps.core import prom_multiproc
from apps.core.backlog_metrics import backlog_page

logger = logging.getLogger(__name__)


def _is_allowed(remote_addr: str) -> bool:
    try:
        address = ipaddress.ip_address(remote_addr)
    except ValueError:
        return False
    for raw in settings.METRICS_ALLOWED_NETWORKS:
        try:
            if address in ipaddress.ip_network(raw, strict=False):
                return True
        except ValueError:
            logger.error("METRICS_ALLOWED_NETWORKS contient une valeur invalide")
    return False


def _multiprocess_page() -> HttpResponse:
    """Page agrégée : fichiers de ce service et dossiers des autres (worker), en lecture."""
    own = prom_multiproc.own_directory()
    extras = list(getattr(settings, "METRICS_EXTRA_MULTIPROC_DIRS", []))
    registry = CollectorRegistry()
    registry.register(prom_multiproc.MultiDirectoryCollector([own, *extras]))  # type: ignore[list-item]
    return HttpResponse(generate_latest(registry), content_type=CONTENT_TYPE_LATEST)


def metrics_view(request: HttpRequest) -> HttpResponse:
    if not settings.METRICS_ENABLED:
        raise Http404
    if not _is_allowed(request.META.get("REMOTE_ADDR", "")):
        return HttpResponseForbidden()
    multiprocess = prom_multiproc.own_directory()
    page = _multiprocess_page() if multiprocess else ExportToDjangoView(request)
    page.write(backlog_page())
    return page
