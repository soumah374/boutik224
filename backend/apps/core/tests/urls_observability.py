"""URLconf de test : vues qui loguent des données sensibles."""

import logging

from celery.signals import before_task_publish
from django.http import HttpRequest, JsonResponse
from django.urls import path

from config.urls import urlpatterns as base_patterns

logger = logging.getLogger(__name__)


def log_view(request: HttpRequest) -> JsonResponse:
    phone = request.GET.get("phone", "")
    logger.info("SMS envoyé à %s", phone, extra={"phone": phone, "token": "tok-live"})
    return JsonResponse({"ok": True})


def publish_view(request: HttpRequest) -> JsonResponse:
    """Simule l'envoi d'une tâche : renvoie l'en-tête que Celery recevrait."""
    headers: dict = {}
    before_task_publish.send(sender="demo", headers=headers)
    return JsonResponse({"request_id": headers.get("request_id")})


urlpatterns = [
    path("_test/log/", log_view),
    path("_test/publish/", publish_view),
    *base_patterns,
]
