"""URLconf de test : vues qui loguent des données sensibles."""

import logging

from django.http import HttpRequest, JsonResponse
from django.urls import path

from config.urls import urlpatterns as base_patterns

logger = logging.getLogger(__name__)


def log_view(request: HttpRequest) -> JsonResponse:
    phone = request.GET.get("phone", "")
    logger.info("SMS envoyé à %s", phone, extra={"phone": phone, "token": "tok-live"})
    return JsonResponse({"ok": True})


urlpatterns = [path("_test/log/", log_view), *base_patterns]
