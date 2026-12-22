"""Liens publics servis à la racine du site (hors /api/v1) : /s/<code>/ et /q/<jeton>/."""

from django.urls import path

from .qr_views import QrLinkView, ShortLinkView

urlpatterns = [
    path("s/<str:code>/", ShortLinkView.as_view(), name="shop-short-link"),
    path("q/<str:token>/", QrLinkView.as_view(), name="shop-qr-link"),
]
