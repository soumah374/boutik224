"""Endpoint /metrics (Prometheus) protégé par liste de réseaux autorisés.

L'adresse testée est `REMOTE_ADDR` (adresse TCP du pair). `X-Forwarded-For` est ignoré :
il est falsifiable par le client. Derrière un reverse proxy, c'est l'adresse du proxy qui est
vue : n'autoriser que le réseau du scraper Prometheus et ne pas router /metrics vers l'extérieur.
"""

import ipaddress
import logging

from django.conf import settings
from django.http import Http404, HttpRequest, HttpResponse, HttpResponseForbidden
from django_prometheus.exports import ExportToDjangoView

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


def metrics_view(request: HttpRequest) -> HttpResponse:
    if not settings.METRICS_ENABLED:
        raise Http404
    if not _is_allowed(request.META.get("REMOTE_ADDR", "")):
        return HttpResponseForbidden()
    return ExportToDjangoView(request)
