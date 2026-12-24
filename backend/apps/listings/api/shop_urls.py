"""Annonces d'une vitrine, servies par `listings` sous `/api/v1/shops/`."""

from django.urls import path

from .listing_views import ShopListingsView

urlpatterns = [
    path("<int:shop_id>/listings/", ShopListingsView.as_view(), name="shops-listings"),
]
