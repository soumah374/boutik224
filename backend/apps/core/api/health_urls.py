"""Sondes d'infrastructure, montées à la racine (`/health/...`), hors `/api/v1`."""

from django.urls import path

from .views import LiveView, ReadyView

urlpatterns = [
    path("live/", LiveView.as_view(), name="health-live"),
    path("ready/", ReadyView.as_view(), name="health-ready"),
]
